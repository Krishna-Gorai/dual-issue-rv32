// 12x12 integer matrix multiply. RV32I has no MUL, so '*' becomes calls to
// libgcc's __mulsi3 (a shift-and-add loop): branchy, call-heavy code.
#include "util.h"

#define N 12
static int A[N][N], B[N][N];

int main(void) {
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            A[i][j] = (i + 2 * j) % 16 - 5;
            B[i][j] = (3 * i + j) % 16 - 7;
        }
    int s = 0;
    for (int i = 0; i < N; i++)
        for (int j = 0; j < N; j++) {
            int acc = 0;
            for (int k = 0; k < N; k++) acc += A[i][k] * B[k][j];
            s += (acc * (i + 1)) ^ j;
        }
    if (s != 14296) { print("matmul bad "); print_hex((unsigned)s); putch('\n'); return 1; }
    print("matmul ok\n");
    return 0;
}
