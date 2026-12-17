// Towers of Hanoi with explicit peg arrays: recursion plus loads/stores.
#include "util.h"

#define DISKS 9
static int peg[3][DISKS + 1];
static int top[3];
static int moves;

__attribute__((noinline)) static void move(int from, int to) {
    int d = peg[from][--top[from]];
    peg[to][top[to]++] = d;
    moves++;
}

__attribute__((noinline)) static void hanoi(int n, int from, int to, int via) {
    if (n == 0) return;
    hanoi(n - 1, from, via, to);
    move(from, to);
    hanoi(n - 1, via, to, from);
}

int main(void) {
    for (int i = 0; i < DISKS; i++) peg[0][i] = DISKS - i;
    top[0] = DISKS;
    hanoi(DISKS, 0, 2, 1);
    if (moves != (1 << DISKS) - 1 || top[2] != DISKS) return 1;
    for (int i = 0; i < DISKS; i++)
        if (peg[2][i] != DISKS - i) return 2;
    print("hanoi ok\n");
    return 0;
}
