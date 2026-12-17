// Bitwise CRC-32 (zlib polynomial). Long chains of dependent ALU ops.
#include "util.h"

#define N 1024
static unsigned char buf[N];

int main(void) {
    for (int i = 0; i < N; i++) buf[i] = (unsigned char)(i * 7 + 3);
    unsigned crc = 0xffffffffu;
    for (int i = 0; i < N; i++) {
        crc ^= buf[i];
        for (int k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xedb88320u & -(crc & 1));
    }
    crc = ~crc;
    if (crc != 0x5d3de8edu) { print("crc32 bad "); print_hex(crc); putch('\n'); return 1; }
    print("crc32 ok\n");
    return 0;
}
