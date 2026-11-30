#ifndef LOL_MONSTER_RECOLOR_HPP
#define LOL_MONSTER_RECOLOR_HPP
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>

// ScummVM loadMonsterShapes draws SHP frame 16 into a cleared page,
// then searches 64 rows in column zero and reads columns 1..8.
// drawMonster uses flags & 7: 0 = original, 1..7 = columns 1..7.
// Missing cells are zero, which preserves the original colour.
inline std::array<uint8_t, 256> monster_recolor(const std::vector<uint8_t>& matrix,
                                               unsigned width, unsigned height,
                                               unsigned variant) {
    std::array<uint8_t, 256> lut{};
    for (unsigned c = 0; c < lut.size(); ++c) lut[c] = uint8_t(c);
    if (!width || !variant || variant > 7 || variant >= width) return lut;
    std::array<bool, 256> seen{};
    for (unsigned y = 0; y < std::min(height, 64u); ++y) {
        const auto c = matrix[y * width];
        if (seen[c]) continue;
        seen[c] = true;
        const auto replacement = matrix[y * width + variant];
        if (replacement) lut[c] = replacement;
    }
    return lut;
}
#endif
