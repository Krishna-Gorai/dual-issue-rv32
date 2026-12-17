// Insertion sort of pseudo-random data. Data-dependent branches.
#include "util.h"

#define N 160
static int v[N];

int main(void) {
    unsigned x = 12345;
    for (int i = 0; i < N; i++) {
        x ^= x << 13; x ^= x >> 17; x ^= x << 5;   // xorshift32
        v[i] = (int)(x & 0xffff) - 0x8000;
    }
    for (int i = 1; i < N; i++) {
        int key = v[i], j = i - 1;
        while (j >= 0 && v[j] > key) { v[j + 1] = v[j]; j--; }
        v[j + 1] = key;
    }
    for (int i = 1; i < N; i++)
        if (v[i - 1] > v[i]) return 1;
    print("sort ok\n");
    return 0;
}
