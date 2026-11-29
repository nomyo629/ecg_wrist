/* Minimal newlib stubs: the firmware does no stdio / file I/O through libc.
 * Defining them here silences the "not implemented" warnings from nosys. */
#include <errno.h>
#include <sys/stat.h>

int _close(int fd)                     { (void)fd; errno = EBADF; return -1; }
int _lseek(int fd, int p, int w)       { (void)fd; (void)p; (void)w; return 0; }
int _read(int fd, char *b, int n)      { (void)fd; (void)b; (void)n; return 0; }
int _write(int fd, const char *b, int n) { (void)fd; (void)b; return n; }
