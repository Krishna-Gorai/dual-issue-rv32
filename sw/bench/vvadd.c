// Vector add: c[i] = a[i] + b[i]. Lots of independent loads/stores and ALU ops.
#include "util.h"

#define N 512
static int a[N], b[N], c[N];

int main(void) {
    for (int i = 0; i < N; i++) { a[i] = i * 3 + 1; b[i] = 1000 - i; }
    for (int i = 0; i < N; i++) c[i] = a[i] + b[i];
    for (int i = 0; i < N; i++)
        if (c[i] != 2 * i + 1001) return 1;
    print("vvadd ok\n");
    return 0;
}
