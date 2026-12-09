/* pl_io_uio.c - Registerzugriff auf die HNAP-PL am Zielsystem (UIO bzw. /dev/mem), siehe pl_io.h
 *
 * DT-Knoten hnap@43c00000 mit compatible = "generic-uio" (sw/dt/hnap_uio.dtsi). Ob generic-uio ohne
 * Bootargument bindet, ist OFFEN (ARCH §9, D07 O4): pl_open("mem") ist der Rueckfall ohne Interrupt
 * (pl_wait_irq fragt dann IRQ_STATUS & IRQ_ENABLE ab, Abstand 100 us).
 */
#define _GNU_SOURCE
#include "pl_io.h"
#include "hnap_regs.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

struct pl_dev {
    int fd;                      /* /dev/uioN oder /dev/mem */
    int is_uio;
    volatile uint32_t *base;     /* HNAP_SIZE Bytes ab HNAP_BASE */
};

/* UIO-Knoten mit dem Namen "hnap" suchen (/sys/class/uio/uioN/name) */
static int find_uio(char *path, size_t n)
{
    DIR *d = opendir("/sys/class/uio");
    struct dirent *e;
    if (!d) return -1;
    while ((e = readdir(d)) != NULL) {
        char fn[300], name[64] = "";
        if (strncmp(e->d_name, "uio", 3)) continue;
        snprintf(fn, sizeof fn, "/sys/class/uio/%s/name", e->d_name);
        FILE *f = fopen(fn, "r");
        if (!f) continue;
        if (fgets(name, sizeof name, f) && !strncmp(name, "hnap", 4)) {
            fclose(f);
            snprintf(path, n, "/dev/%s", e->d_name);
            closedir(d);
            return 0;
        }
        fclose(f);
    }
    closedir(d);
    return -1;
}

pl_dev *pl_open(const char *name)
{
    char path[300];
    pl_dev *d = calloc(1, sizeof *d);
    if (!d) return NULL;
    if (name && !strcmp(name, "mem")) {
        const char *mem = getenv("HNAP_MEM");   /* nur fuer Pruefungen ohne Geraet (AP-51), Vorgabe /dev/mem */
        d->fd = open((mem && *mem) ? mem : "/dev/mem", O_RDWR | O_SYNC);
        if (d->fd < 0) { free(d); return NULL; }
        d->base = mmap(NULL, HNAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, d->fd, HNAP_BASE);
        d->is_uio = 0;
    } else {
        if (!name) {
            if (find_uio(path, sizeof path) < 0) { free(d); errno = ENODEV; return NULL; }
            name = path;
        }
        d->fd = open(name, O_RDWR | O_SYNC);
        if (d->fd < 0) { free(d); return NULL; }
        /* UIO: Abbildung 0 = erstes reg-Paar des DT-Knotens, Offset = Index * Seitengroesse */
        d->base = mmap(NULL, HNAP_SIZE, PROT_READ | PROT_WRITE, MAP_SHARED, d->fd, 0);
        d->is_uio = 1;
    }
    if (d->base == MAP_FAILED) { int e = errno; close(d->fd); free(d); errno = e; return NULL; }
    return d;
}

void pl_close(pl_dev *d)
{
    if (!d) return;
    munmap((void *)d->base, HNAP_SIZE);
    close(d->fd);
    free(d);
}

uint32_t pl_rd(pl_dev *d, uint32_t off) { return d->base[off >> 2]; }
void pl_wr(pl_dev *d, uint32_t off, uint32_t val) { d->base[off >> 2] = val; }

int pl_wait_irq(pl_dev *d, int timeout_ms)
{
    if (d->is_uio) {
        uint32_t one = 1, cnt;
        if (write(d->fd, &one, sizeof one) != (ssize_t)sizeof one) return -1;   /* Interrupt freigeben */
        struct pollfd p = { .fd = d->fd, .events = POLLIN };
        int r = poll(&p, 1, timeout_ms);
        if (r <= 0) return (r == 0) ? 0 : -1;
        if (read(d->fd, &cnt, sizeof cnt) != (ssize_t)sizeof cnt) return -1;
        return 1;
    }
    /* /dev/mem: Abfrage */
    uint64_t t0 = pl_time_us(d);
    for (;;) {
        if (pl_rd(d, HNAP_REG_IRQ_STATUS) & pl_rd(d, HNAP_REG_IRQ_ENABLE)) return 1;
        if (timeout_ms >= 0 && pl_time_us(d) - t0 >= (uint64_t)timeout_ms * 1000u) return 0;
        pl_sleep_us(d, 100);
    }
}

void pl_sleep_us(pl_dev *d, uint32_t us)
{
    (void)d;
    struct timespec ts = { .tv_sec = us / 1000000u, .tv_nsec = (long)(us % 1000000u) * 1000L };
    while (nanosleep(&ts, &ts) < 0 && errno == EINTR) { }
}

uint64_t pl_time_us(pl_dev *d)
{
    (void)d;
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000u + (uint64_t)ts.tv_nsec / 1000u;
}
