/* Owned positive control for diagnostic interposition, not a tar oracle. */
#define _GNU_SOURCE
#include <stdlib.h>
#include <sys/wait.h>
#include <unistd.h>
extern char **environ;
int main(void) {
    int p[2];
    if (pipe(p) != 0) return 10;
    pid_t child = fork();
    if (child < 0) return 11;
    if (child == 0) {
        close(p[0]);
        if (write(p[1], "x", 1) != 1) _exit(12);
        close(p[1]);
        char *args[] = {"true", NULL};
        execve("/bin/true", args, environ);
        _exit(13);
    }
    close(p[1]);
    char byte = 0;
    if (read(p[0], &byte, 1) != 1 || byte != 'x') return 14;
    close(p[0]);
    int status = 0;
    if (waitpid(child, &status, 0) != child || !WIFEXITED(status) || WEXITSTATUS(status)) return 15;
    return write(1, &byte, 1) == 1 ? 0 : 16;
}
