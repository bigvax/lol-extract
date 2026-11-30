#include "../monster_recolor.hpp"
#include <cassert>
#include <iostream>
int main() {
    // First matching row wins even when its replacement is zero.
    const std::vector<uint8_t> narrow{5,0,8, 5,9,10, 255,7,0, 0,4,5};
    auto a = monster_recolor(narrow,3,4,1);
    assert(a[5] == 5 && a[255] == 7 && a[0] == 4 && a[6] == 6);
    auto b = monster_recolor(narrow,3,4,2);
    assert(b[5] == 8 && b[255] == 255 && b[0] == 5);
    for (unsigned v : {0u,3u,7u,8u}) {
        const auto lut = monster_recolor(narrow,3,4,v);
        for (unsigned i = 0; i < 256; ++i) assert(lut[i] == i);
    }
    std::vector<uint8_t> tall(65*9,0);
    tall[63*9] = 9; tall[63*9+7] = 42;
    tall[64*9] = 10; tall[64*9+7] = 43;
    tall[63*9+8] = 44;
    auto c = monster_recolor(tall,9,65,7);
    assert(c[9] == 42 && c[10] == 10);
    assert(monster_recolor(tall,9,65,8)[9] == 9);
    std::cout << "PASS: first match, zero replacement, narrow/tall matrix, variants 0..7\n";
}
