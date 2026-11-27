import math
import random
from dataclasses import dataclass

OPERATIONS = ["add", "sub", "mul", "div", "percent", "power", "root", "fraction"]
BASE_POINTS = {
    "add": 10,
    "sub": 12,
    "mul": 16,
    "div": 18,
    "percent": 20,
    "power": 22,
    "root": 24,
    "fraction": 26,
}
LABELS = {
    "add": "Adição",
    "sub": "Subtração",
    "mul": "Multiplicação",
    "div": "Divisão",
    "percent": "Porcentagem",
    "power": "Potenciação",
    "root": "Radiciação",
    "fraction": "Frações",
}

_SUPERSCRIPTS = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
_SUBSCRIPTS = str.maketrans("0123456789", "₀₁₂₃₄₅₆₇₈₉")
FRACTION_GLYPHS = {
    (1, 2): "½",
    (1, 3): "⅓",
    (2, 3): "⅔",
    (1, 4): "¼",
    (3, 4): "¾",
    (1, 5): "⅕",
    (2, 5): "⅖",
    (3, 5): "⅗",
    (4, 5): "⅘",
    (1, 6): "⅙",
    (5, 6): "⅚",
    (1, 8): "⅛",
    (3, 8): "⅜",
    (5, 8): "⅝",
    (7, 8): "⅞",
}


def sup(value: int) -> str:
    return str(value).translate(_SUPERSCRIPTS)


def sub(value: int) -> str:
    return str(value).translate(_SUBSCRIPTS)


def fraction(numerator: int, denominator: int) -> str:
    return FRACTION_GLYPHS.get((numerator, denominator), f"{sup(numerator)}⁄{sub(denominator)}")


@dataclass
class GeneratedQuestion:
    display: str
    operation: str
    correct: float
    operands: list[float]
    alternatives: list[float]
    correct_index: int
    magnitude: int
    operand_count: int = 2
    fraction: tuple[int, int] | None = None


def fmt(value: float) -> str:
    rounded = round(float(value), 2)
    if abs(rounded - int(rounded)) < 1e-9:
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def _build(
    display: str,
    operation: str,
    correct: float,
    operands: list[float],
    wrong_values: tuple[float, ...] = (),
    operand_count: int = 2,
    fraction: tuple[int, int] | None = None,
) -> GeneratedQuestion:
    value = round(float(correct), 2)
    rendered = fmt(value)
    precision = len(rendered.split(".")[1]) if "." in rendered else 0
    quantum = 10 ** -precision
    scale = max(abs(value), max((abs(op) for op in operands), default=0), 1)
    step = max(quantum, round(scale * random.uniform(0.05, 0.13), precision))
    if precision and "." not in fmt(step):
        step = round(step + quantum, precision)
    band = max(4 * step, scale * 0.4)

    def usable(candidate: float) -> bool:
        if candidate < 0 or ("." in fmt(candidate)) != (precision > 0):
            return False
        distance = abs(candidate - value)
        if distance < quantum or distance > band:
            return False
        return not any(abs(candidate - item) < quantum / 2 for item in unique)

    candidates = [
        round(value + factor * step, precision)
        for factor in (1, -1, 2, -2, 3, -3, 4, -4)
    ]
    candidates.extend(round(float(item), precision) for item in wrong_values)

    unique: list[float] = []
    for candidate in candidates:
        if usable(candidate):
            unique.append(candidate)
            if len(unique) == 3:
                break

    offset = step
    for _ in range(1000):
        if len(unique) == 3:
            break
        for sign in (1, -1):
            candidate = round(value + sign * offset, precision)
            if usable(candidate):
                unique.append(candidate)
                if len(unique) == 3:
                    break
        offset += step

    if len(unique) < 3:
        # Fallback para arredondamentos extremos: passos de um quantum
        # preservam a mesma representação decimal da resposta correta.
        for factor in range(1, 1000):
            if len(unique) == 3:
                break
            for sign in (1, -1):
                candidate = round(value + sign * factor * quantum, precision)
                if (
                    candidate >= 0
                    and candidate not in unique
                    and ("." in fmt(candidate)) == (precision > 0)
                ):
                    unique.append(candidate)
                    if len(unique) == 3:
                        break

    alternatives = random.sample(unique, 3) + [value]
    random.shuffle(alternatives)
    return GeneratedQuestion(
        display=display,
        operation=operation,
        correct=value,
        operands=operands,
        alternatives=alternatives,
        correct_index=alternatives.index(value),
        magnitude=int(max((abs(op) for op in operands), default=0)),
        operand_count=operand_count,
        fraction=fraction,
    )


def generate_question(operation: str, min_range: int, max_range: int) -> GeneratedQuestion:
    low, high = min(min_range, max_range), max(min_range, max_range)

    if operation == "add":
        a, b = random.randint(low, high), random.randint(low, high)
        return _build(f"{a} + {b}", operation, a + b, [a, b])

    if operation == "sub":
        a = random.randint(low, high)
        b = random.randint(low, a)
        return _build(f"{a} − {b}", operation, a - b, [a, b])

    if operation == "mul":
        a = random.randint(low, high)
        b_limit = max(2, min(high, 12))
        b = random.randint(min(low, b_limit), b_limit)
        return _build(f"{a} x {b}", operation, a * b, [a, b])

    if operation == "div":
        b = random.randint(max(2, low), max(2, high))
        top = max(1, high // b)
        quotient = random.randint(1, top)
        a = b * quotient
        return _build(f"{a} ÷ {b}", operation, quotient, [a, b])

    if operation == "percent":
        percent = random.choice([5, 10, 15, 20, 25, 30, 50, 75])
        step = 100 // math.gcd(100, percent)
        lowest = max(step, math.ceil(low / step) * step)
        highest = max(lowest, (high // step) * step)
        base = random.randint(lowest, highest)
        return _build(
            f"{percent}% de {base}",
            operation,
            base * percent / 100,
            [base],
            wrong_values=(
                base * max(0, percent - 5) / 100,
                base * min(100, percent + 5) / 100,
            ),
        )

    if operation == "power":
        base = random.randint(2, max(2, min(high, 12)))
        exponent = random.choice([2, 3])
        return _build(f"{base}{sup(exponent)}", operation, base**exponent, [base])

    if operation == "root":
        exponent = random.choice([2, 3])
        maximum = max(1, int(high ** (1 / exponent)))
        root = random.randint(1, min(12, maximum))
        value = root**exponent
        symbol = "√" if exponent == 2 else "∛"
        return _build(f"{symbol}{value}", operation, root, [value])

    denominator = random.choice([2, 3, 4, 5])
    numerator = random.randint(1, denominator - 1)
    divisor = math.gcd(numerator, denominator)
    numerator, denominator = numerator // divisor, denominator // divisor
    lowest = max(1, low)
    highest = max(lowest, high)
    for _ in range(100):
        base = random.randint(lowest, highest)
        exact = base * numerator / denominator
        if abs(exact - round(exact, 2)) < 1e-9:
            break
    else:
        base = (highest // denominator) * denominator or denominator
        exact = base * numerator / denominator
    return _build(
        f"{fraction(numerator, denominator)} de {base}",
        operation,
        round(exact, 2),
        [base],
        wrong_values=(base * (denominator - numerator) / denominator,),
        fraction=(numerator, denominator),
    )


def _small(low: int, high: int, maximum: int = 12) -> int:
    return random.randint(2, max(2, min(high, maximum)))


def _three_same(operation: str, low: int, high: int) -> GeneratedQuestion | None:
    """Repete o mesmo operador com três números, mantendo contas mentalmente viáveis."""
    if operation == "add":
        a, b, c = (random.randint(low, high) for _ in range(3))
        return _build(f"{a} + {b} + {c}", operation, a + b + c, [a, b, c], operand_count=3)

    if operation == "sub":
        if high < low * 2:
            return None
        a = random.randint(low * 2, high)
        b = random.randint(low, a - low)
        c = random.randint(low, a - b)
        return _build(f"{a} − {b} − {c}", operation, a - b - c, [a, b, c], operand_count=3)

    if operation == "mul":
        b, c = _small(low, high), _small(low, high)
        ceiling = max(low, min(high, 10_000 // (b * c)))
        if ceiling < low:
            return None
        a = random.randint(low, ceiling)
        return _build(f"{a} x {b} x {c}", operation, a * b * c, [a, b, c], operand_count=3)

    if operation == "div":
        b, c = _small(low, high), _small(low, high)
        divisor = b * c
        if divisor > high:
            return None
        quotient = random.randint(max(1, low // divisor), max(1, high // divisor))
        a = quotient * divisor
        return _build(
            f"{a} ÷ {b} ÷ {c}",
            operation,
            quotient,
            [a, b, c],
            wrong_values=(quotient * b, quotient * c),
            operand_count=3,
        )
    return None


def _three_mixed(low: int, high: int) -> GeneratedQuestion | None:
    """Expressões com precedência; os distratores exploram o erro de ignora-la."""
    recipes = ["add_mul", "mul_add", "sub_mul", "div_add"]
    random.shuffle(recipes)
    for recipe in recipes:
        if recipe == "add_mul":
            b, c = _small(low, high), _small(low, high)
            if b * c > high:
                continue
            a = random.randint(low, high)
            return _build(
                f"{a} + {b} x {c}",
                "add",
                a + b * c,
                [a, b, c],
                wrong_values=((a + b) * c, a + b + c),
                operand_count=3,
            )

        if recipe == "mul_add":
            b = _small(low, high)
            if high < b * low:
                continue
            a = random.randint(low, max(low, high // b))
            c = random.randint(low, high)
            return _build(
                f"{a} x {b} + {c}",
                "mul",
                a * b + c,
                [a, b, c],
                wrong_values=(a * (b + c), a * b - c),
                operand_count=3,
            )

        if recipe == "sub_mul":
            b, c = _small(low, high), _small(low, high)
            product = b * c
            if product + low > high:
                continue
            a = random.randint(product + low, high)
            return _build(
                f"{a} − {b} x {c}",
                "sub",
                a - product,
                [a, b, c],
                wrong_values=((a - b) * c, a - b - c),
                operand_count=3,
            )

        b = _small(low, high)
        if high < b + low:
            continue
        quotient = random.randint(max(1, low // b), max(1, high // b))
        a = quotient * b
        c = random.randint(low, high)
        return _build(
            f"{a} ÷ {b} + {c}",
            "div",
            quotient + c,
            [a, b, c],
            wrong_values=(a + c, quotient * b + c),
            operand_count=3,
        )
    return None


def generate_multi_question(
    operations: list[str], min_range: int, max_range: int
) -> GeneratedQuestion:
    low, high = min(min_range, max_range), max(min_range, max_range)
    roll = random.random()
    if roll < 0.45:
        return generate_question(random.choice(operations), low, high)

    arithmetic = [op for op in operations if op in {"add", "sub", "mul", "div"}]
    if arithmetic:
        if roll < 0.72:
            three_same = _three_same(random.choice(arithmetic), low, high)
            if three_same:
                return three_same
        three_mixed = _three_mixed(low, high)
        if three_mixed:
            return three_mixed
    return generate_question(random.choice(operations), low, high)


def generate_questions(
    operations: list[str], min_range: int, max_range: int, count: int
) -> list[GeneratedQuestion]:
    if isinstance(operations, str):
        operations = [operations]
    return [
        generate_multi_question(operations, min_range, max_range) for _ in range(count)
    ]
