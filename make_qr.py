from __future__ import annotations

from pathlib import Path
from urllib.parse import parse_qs, urlparse
import re

from PIL import Image


VERSION = 4
SIZE = VERSION * 4 + 17
DATA_CODEWORDS = 80
ECC_CODEWORDS = 20
MAX_INPUT_BYTES = 78
MASK_PATTERN = 0
QUIET_ZONE = 4
OUTPUT_SIZE = 600
FORMAT_BITS = (
    0x77C4,
    0x72F3,
    0x7DAA,
    0x789D,
    0x662F,
    0x6318,
    0x6C41,
    0x6976,
)


def default_output_name(url: str) -> str:
    parsed = urlparse(url.strip())
    query = parse_qs(parsed.query)
    base_name = query.get("quiz", [""])[0] or parsed.path.rsplit("/", 1)[-1] or parsed.netloc or "qr-code"
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "-", base_name).strip("-._")
    if not sanitized:
        sanitized = "qr-code"
    return f"{sanitized}-qr"


def normalize_output_base(output_path: Path) -> Path:
    output_path = Path(output_path)
    if output_path.suffix:
        return output_path.with_suffix("")
    return output_path


def write_qr_png(text: str, output_path: Path) -> Path:
    matrix = encode_qr_matrix(text)
    image = render_png(matrix)
    output_path = Path(output_path)
    if not output_path.suffix:
        output_path = output_path.with_suffix(".png")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(output_path, format="PNG")
    return output_path


def write_qr_svg(text: str, output_path: Path) -> Path:
    matrix = encode_qr_matrix(text)
    output_path = Path(output_path)
    if not output_path.suffix:
        output_path = output_path.with_suffix(".svg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(render_svg(matrix), encoding="utf-8")
    return output_path


def write_qr_files(text: str, output_path: Path) -> tuple[Path, Path]:
    output_base = normalize_output_base(output_path)
    png_path = write_qr_png(text, output_base.with_suffix(".png"))
    svg_path = write_qr_svg(text, output_base.with_suffix(".svg"))
    return png_path, svg_path


def encode_qr_matrix(text: str) -> list[list[bool]]:
    data = text.strip().encode("utf-8")
    if not data:
        raise ValueError("URL must not be empty.")
    if len(data) > MAX_INPUT_BYTES:
        raise ValueError(f"URL is too long for the offline QR script. Limit: {MAX_INPUT_BYTES} UTF-8 bytes.")

    codewords = make_data_codewords(data)
    codewords.extend(reed_solomon_remainder(codewords, ECC_CODEWORDS))

    matrix = [[False for _ in range(SIZE)] for _ in range(SIZE)]
    is_function = [[False for _ in range(SIZE)] for _ in range(SIZE)]

    draw_finder(matrix, is_function, 0, 0)
    draw_finder(matrix, is_function, SIZE - 7, 0)
    draw_finder(matrix, is_function, 0, SIZE - 7)
    draw_alignment(matrix, is_function, 26, 26)
    draw_timing(matrix, is_function)
    reserve_format_areas(is_function)
    set_module(matrix, is_function, 8, SIZE - 8, True)
    set_module(matrix, is_function, 8, VERSION * 4 + 9, True)

    place_data_bits(matrix, is_function, codewords)
    apply_mask(matrix, is_function, MASK_PATTERN)
    draw_format_bits(matrix, is_function, MASK_PATTERN)
    return matrix


def render_png(matrix: list[list[bool]]) -> Image.Image:
    full_size = SIZE + QUIET_ZONE * 2
    image = Image.new("1", (full_size, full_size), 1)
    pixels = image.load()
    for y, row in enumerate(matrix):
        for x, is_dark in enumerate(row):
            if is_dark:
                pixels[x + QUIET_ZONE, y + QUIET_ZONE] = 0
    return image.resize((OUTPUT_SIZE, OUTPUT_SIZE), Image.Resampling.NEAREST)


def render_svg(matrix: list[list[bool]]) -> str:
    full_size = SIZE + QUIET_ZONE * 2
    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{OUTPUT_SIZE}" height="{OUTPUT_SIZE}" '
            f'viewBox="0 0 {full_size} {full_size}" shape-rendering="crispEdges">'
        ),
        f'<rect width="{full_size}" height="{full_size}" fill="#fff"/>',
    ]
    for y, row in enumerate(matrix):
        for x, is_dark in enumerate(row):
            if is_dark:
                parts.append(
                    f'<rect x="{x + QUIET_ZONE}" y="{y + QUIET_ZONE}" width="1" height="1" fill="#000"/>'
                )
    parts.append("</svg>")
    return "".join(parts)


def main() -> None:
    url = prompt_nonempty("URL: ")
    file_name = input("File name (Enter for auto): ").strip()
    output_name = file_name or default_output_name(url)
    png_path, svg_path = write_qr_files(url, Path.cwd() / output_name)
    print(f"Saved QR codes to {png_path.name} and {svg_path.name}")


def prompt_nonempty(prompt: str) -> str:
    while True:
        value = input(prompt).strip()
        if value:
            return value
        print("Please enter a URL.")


def make_data_codewords(data: bytes) -> list[int]:
    bits: list[int] = []
    append_bits(bits, 0b0100, 4)
    append_bits(bits, len(data), 8)
    for byte in data:
        append_bits(bits, byte, 8)

    capacity = DATA_CODEWORDS * 8
    bits.extend([0] * min(4, capacity - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = []
    for start in range(0, len(bits), 8):
        value = 0
        for bit in bits[start:start + 8]:
            value = (value << 1) | bit
        codewords.append(value)

    pad_bytes = (0xEC, 0x11)
    while len(codewords) < DATA_CODEWORDS:
        codewords.append(pad_bytes[len(codewords) % 2])
    return codewords


def append_bits(bit_buffer: list[int], value: int, bit_count: int) -> None:
    for shift in range(bit_count - 1, -1, -1):
        bit_buffer.append((value >> shift) & 1)


def draw_finder(matrix: list[list[bool]], is_function: list[list[bool]], left: int, top: int) -> None:
    for dy in range(-1, 8):
        for dx in range(-1, 8):
            x = left + dx
            y = top + dy
            if 0 <= x < SIZE and 0 <= y < SIZE:
                is_function[y][x] = True
                in_core = 0 <= dx <= 6 and 0 <= dy <= 6
                is_dark = in_core and (
                    dx in (0, 6)
                    or dy in (0, 6)
                    or (2 <= dx <= 4 and 2 <= dy <= 4)
                )
                matrix[y][x] = is_dark


def draw_alignment(matrix: list[list[bool]], is_function: list[list[bool]], center_x: int, center_y: int) -> None:
    for dy in range(-2, 3):
        for dx in range(-2, 3):
            x = center_x + dx
            y = center_y + dy
            is_function[y][x] = True
            matrix[y][x] = max(abs(dx), abs(dy)) != 1


def draw_timing(matrix: list[list[bool]], is_function: list[list[bool]]) -> None:
    for i in range(8, SIZE - 8):
        value = i % 2 == 0
        if not is_function[6][i]:
            set_module(matrix, is_function, i, 6, value)
        if not is_function[i][6]:
            set_module(matrix, is_function, 6, i, value)


def reserve_format_areas(is_function: list[list[bool]]) -> None:
    for i in range(9):
        if i != 6:
            is_function[8][i] = True
            is_function[i][8] = True
    for i in range(8):
        is_function[8][SIZE - 1 - i] = True
        is_function[SIZE - 1 - i][8] = True


def set_module(
    matrix: list[list[bool]],
    is_function: list[list[bool]],
    x: int,
    y: int,
    value: bool,
) -> None:
    matrix[y][x] = value
    is_function[y][x] = True


def place_data_bits(matrix: list[list[bool]], is_function: list[list[bool]], codewords: list[int]) -> None:
    bit_index = 0
    right = SIZE - 1
    upward = True

    while right > 0:
        if right == 6:
            right -= 1

        rows = range(SIZE - 1, -1, -1) if upward else range(SIZE)
        for y in rows:
            for x in (right, right - 1):
                if is_function[y][x]:
                    continue
                bit = False
                if bit_index < len(codewords) * 8:
                    bit = ((codewords[bit_index // 8] >> (7 - (bit_index % 8))) & 1) == 1
                    bit_index += 1
                matrix[y][x] = bit

        upward = not upward
        right -= 2


def apply_mask(matrix: list[list[bool]], is_function: list[list[bool]], mask: int) -> None:
    if mask != 0:
        raise ValueError("Only mask 0 is supported.")
    for y in range(SIZE):
        for x in range(SIZE):
            if not is_function[y][x] and (x + y) % 2 == 0:
                matrix[y][x] = not matrix[y][x]


def draw_format_bits(matrix: list[list[bool]], is_function: list[list[bool]], mask: int) -> None:
    bits = FORMAT_BITS[mask]

    for i in range(6):
        set_module(matrix, is_function, 8, i, get_bit(bits, i))
    set_module(matrix, is_function, 8, 7, get_bit(bits, 6))
    set_module(matrix, is_function, 8, 8, get_bit(bits, 7))
    set_module(matrix, is_function, 7, 8, get_bit(bits, 8))
    for i in range(9, 15):
        set_module(matrix, is_function, 14 - i, 8, get_bit(bits, i))

    for i in range(8):
        set_module(matrix, is_function, SIZE - 1 - i, 8, get_bit(bits, i))
    for i in range(8, 15):
        set_module(matrix, is_function, 8, SIZE - 15 + i, get_bit(bits, i))
    set_module(matrix, is_function, 8, SIZE - 8, True)


def get_bit(value: int, index: int) -> bool:
    return ((value >> index) & 1) != 0


def reed_solomon_remainder(data: list[int], degree: int) -> list[int]:
    generator = reed_solomon_generator(degree)
    result = [0] * degree

    for byte in data:
        factor = byte ^ result[0]
        result = result[1:] + [0]
        for i, coefficient in enumerate(generator):
            result[i] ^= gf_multiply(coefficient, factor)

    return result


def reed_solomon_generator(degree: int) -> list[int]:
    coefficients = [1]
    for i in range(degree):
        coefficients = poly_multiply(coefficients, [1, gf_pow(2, i)])
    return coefficients[1:]


def poly_multiply(left: list[int], right: list[int]) -> list[int]:
    result = [0] * (len(left) + len(right) - 1)
    for i, left_value in enumerate(left):
        for j, right_value in enumerate(right):
            result[i + j] ^= gf_multiply(left_value, right_value)
    return result


def gf_pow(base: int, exponent: int) -> int:
    value = 1
    for _ in range(exponent):
        value = gf_multiply(value, base)
    return value


def gf_multiply(left: int, right: int) -> int:
    result = 0
    while right:
        if right & 1:
            result ^= left
        left <<= 1
        if left & 0x100:
            left ^= 0x11D
        right >>= 1
    return result


if __name__ == "__main__":
    main()
