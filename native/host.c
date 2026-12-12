// SPDX-License-Identifier: GPL-3.0-only
// The only native module is statically linked. Apply both kernel policies
// before starting Lua, including during PoB's own initialization.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/landlock.h>
#include <seccomp.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <lua.h>
#include <lualib.h>
#include <lauxlib.h>

extern int luaopen_utf8(lua_State *);

static void fail(void) {
    fputs("Cannot isolate calculation worker. Check Landlock and seccomp.\n", stderr);
    _exit(77);
}

static void limit(int resource, rlim_t value) {
    const struct rlimit lim = {value, value};
    if (setrlimit(resource, &lim)) fail();
}

static void sandbox(void) {
    limit(RLIMIT_CORE, 0);
    limit(RLIMIT_AS, 1536UL * 1024 * 1024);
    limit(RLIMIT_NOFILE, 32);
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) ||
        prctl(PR_SET_DUMPABLE, 0, 0, 0, 0) || close_range(3, ~0U, 0)) fail();

    // The current directory contains only our packaged engine and its bridge.
    const struct landlock_ruleset_attr rules = {
        .handled_access_fs = LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR |
                             LANDLOCK_ACCESS_FS_WRITE_FILE | LANDLOCK_ACCESS_FS_EXECUTE
    };
    int fd = syscall(SYS_landlock_create_ruleset, &rules, sizeof(rules), 0);
    int root = open(".", O_PATH | O_DIRECTORY | O_CLOEXEC);
    const struct landlock_path_beneath_attr allow = {
        .allowed_access = LANDLOCK_ACCESS_FS_READ_FILE | LANDLOCK_ACCESS_FS_READ_DIR,
        .parent_fd = root
    };
    if (fd < 0 || root < 0 ||
        syscall(SYS_landlock_add_rule, fd, LANDLOCK_RULE_PATH_BENEATH, &allow, 0) ||
        syscall(SYS_landlock_restrict_self, fd, 0)) fail();
    close(root);
    close(fd);
    if (chdir("src")) fail();

    // No sockets, process creation, exec, file mutation or device control.
    // mmap/mprotect are needed by LuaJIT. Landlock bounds read-only openat.
    scmp_filter_ctx ctx = seccomp_init(SCMP_ACT_ERRNO(EPERM));
    const int calls[] = {
        SCMP_SYS(read), SCMP_SYS(write), SCMP_SYS(close), SCMP_SYS(lseek),
        SCMP_SYS(fstat), SCMP_SYS(newfstatat), SCMP_SYS(statx),
        SCMP_SYS(brk), SCMP_SYS(mmap), SCMP_SYS(munmap), SCMP_SYS(mremap),
        SCMP_SYS(mprotect), SCMP_SYS(madvise), SCMP_SYS(futex),
        SCMP_SYS(clock_gettime), SCMP_SYS(gettimeofday), SCMP_SYS(getrusage),
        SCMP_SYS(rt_sigaction), SCMP_SYS(rt_sigprocmask), SCMP_SYS(rt_sigreturn),
        SCMP_SYS(getrandom), SCMP_SYS(exit), SCMP_SYS(exit_group)
    };
    if (!ctx) fail();
    for (size_t i = 0; i < sizeof(calls) / sizeof(*calls); i++)
        if (seccomp_rule_add(ctx, SCMP_ACT_ALLOW, calls[i], 0)) fail();
    if (seccomp_rule_add(ctx, SCMP_ACT_ALLOW, SCMP_SYS(openat), 1,
        SCMP_A2(SCMP_CMP_MASKED_EQ, O_ACCMODE | O_CREAT | O_TRUNC | O_APPEND, O_RDONLY)) ||
        seccomp_load(ctx)) fail();
    seccomp_release(ctx);
}

int main(void) {
    sandbox();
    lua_State *L = luaL_newstate();
    if (!L) return 1;
    luaL_openlibs(L);
    lua_getglobal(L, "package");
    lua_getfield(L, -1, "preload");
    lua_pushcfunction(L, luaopen_utf8);
    lua_setfield(L, -2, "lua-utf8");
    lua_pop(L, 2);
    if (luaL_dofile(L, "../worker.lua")) {
        // Never echo a Lua traceback with item or build contents.
        fputs("PoB worker failed.\n", stderr);
        return 1;
    }
    lua_close(L);
    return 0;
}
