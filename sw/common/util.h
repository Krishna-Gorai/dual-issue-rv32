#ifndef UTIL_H
#define UTIL_H

#define UART (*(volatile unsigned int *)0x10000000)

static inline void putch(char c) { UART = (unsigned char)c; }

static inline void print(const char *s) {
    while (*s) putch(*s++);
}

static inline void print_hex(unsigned v) {
    for (int i = 28; i >= 0; i -= 4) putch("0123456789abcdef"[(v >> i) & 15]);
}

#endif
