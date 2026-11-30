"""A fixed 64-bit integer hash, so "hashed" variants are reproducible and known to the adversary."""

MASK = (1 << 64) - 1


def hash64(*values: int) -> int:
    """SplitMix64-style mixing of the given integers into one 64-bit value."""
    x = 0x9E3779B97F4A7C15
    for v in values:
        x = (x + (v & MASK) + 0x9E3779B97F4A7C15) & MASK
        x = ((x ^ (x >> 30)) * 0xBF58476D1CE4E5B9) & MASK
        x = ((x ^ (x >> 27)) * 0x94D049BB133111EB) & MASK
        x ^= x >> 31
    return x
