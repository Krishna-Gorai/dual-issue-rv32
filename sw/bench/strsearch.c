// Naive substring counting over a text: byte loads and short inner loops.
#include "util.h"

static const char text[] =
    "the quick brown fox jumps over the lazy dog. the dog sleeps; the fox runs. "
    "a superscalar core issues more than one instruction per cycle when the "
    "instructions are independent and the pipes they need are free. the end.";

static int count(const char *t, const char *p) {
    int n = 0;
    for (int i = 0; t[i]; i++) {
        int j = 0;
        while (p[j] && t[i + j] == p[j]) j++;
        if (!p[j]) n++;
    }
    return n;
}

int main(void) {
    if (count(text, "the") != 8) return 1;
    if (count(text, "fox") != 2) return 2;
    if (count(text, "in") != 3) return 3;
    if (count(text, "e ") != 13) return 4;
    print("strsearch ok\n");
    return 0;
}
