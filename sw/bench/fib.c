// Recursive Fibonacci: calls, returns (JALR) and stack traffic.
#include "util.h"

__attribute__((noinline)) static int fib(int n) {
    return n < 2 ? n : fib(n - 1) + fib(n - 2);
}

int main(void) {
    if (fib(17) != 1597) return 1;
    print("fib ok\n");
    return 0;
}
