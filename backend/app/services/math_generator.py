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


@dataclass
class GeneratedQuestion:
    display: str
    operation: str
    correct: float
    operands: list[float]
    alternatives: list[float]
    correct_index: int
    magnitude: int


def fmt(value: float) -> str:
    rounded = round(float(value), 2)
    if abs(rounded - int(rounded)) < 1e-9:
        return str(int(rounded))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def _build(
    display: str, operation: str, correct: float, operands: list[float]
) -> GeneratedQuestion:
    candidates = [
        correct + 1,
        correct - 1,
        correct + 2,
        correct - 2,
        correct + 10,
        correct - 10,
        round(correct * 1.1, 2),
        round(correct * 0.9, 2),
    ]
    if len(operands) >= 2:
        a, b = operands[0], operands[1]
        wrong = {
            "add": a - b,
            "sub": a + b,
            "mul": a + b,
            "div": a * b,
            "percent": correct + 5,
            "power": operands[0] * 2,
            "root": correct + 3,
            "fraction": correct + 2,
        }.get(operation)
        if wrong is not None:
            candidates.append(float(wrong))
    if correct >= 10 and int(correct) == correct:
        candidates.append(float(str(int(correct))[::-1]))

    unique: list[float] = []
    for value in candidates:
        if value < 0 or any(abs(value - item) < 1e-9 for item in unique):
            continue
        if abs(value - correct) < 1e-9:
            continue
        unique.append(round(float(value), 2))
    if len(unique) < 3:
        offset = 3
        while len(unique) < 3:
            value = correct + offset
            if value >= 0 and not any(abs(value - item) < 1e-9 for item in unique):
                unique.append(round(float(value), 2))
            offset += 1

    alternatives = random.sample(unique, 3) + [round(float(correct), 2)]
    random.shuffle(alternatives)
    return GeneratedQuestion(
        display=display,
        operation=operation,
        correct=round(float(correct), 2),
        operands=operands,
        alternatives=alternatives,
        correct_index=alternatives.index(round(float(correct), 2)),
        magnitude=int(max((abs(op) for op in operands), default=0)),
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
        return _build(f"{a} × {b}", operation, a * b, [a, b])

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
        return _build(f"{percent}% de {base}", operation, base * percent / 100, [base])

    if operation == "power":
        base = random.randint(2, max(2, min(high, 12)))
        exponent = random.choice([2, 3])
        return _build(f"{base}^{exponent}", operation, base**exponent, [base])

    if operation == "root":
        exponent = random.choice([2, 3])
        maximum = max(1, int(high ** (1 / exponent)))
        root = random.randint(1, min(12, maximum))
        value = root**exponent
        symbol = "√" if exponent == 2 else "∛"
        return _build(f"{symbol}{value}", operation, root, [value])

    denominator = random.choice([2, 3, 4, 5])
    numerator = random.randint(1, denominator - 1)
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
        f"{numerator}/{denominator} de {base}",
        operation,
        round(exact, 2),
        [base],
    )


def generate_questions(
    operations: list[str], min_range: int, max_range: int, count: int
) -> list[GeneratedQuestion]:
    return [
        generate_question(random.choice(operations), min_range, max_range)
        for _ in range(count)
    ]
