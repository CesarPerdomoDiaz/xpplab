"""Eligibility checks for the experimental fixed-step batch evaluator."""
import math
import re


NAME = r"[a-z][a-z0-9_]{0,7}"
NUMBER = r"(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
TOKEN = re.compile(rf"{NUMBER}|{NAME}|[()+*/^-]")
FUNCTIONS = {"sin", "cos", "exp", "tanh"}


def check_expression(expression, symbols):
    """Check operand and operator positions without changing XPPAUT's evaluation order."""
    operand_needed, function_pending, depth = True, False, 0
    tokens = re.compile(rf"\s+|{TOKEN.pattern}|.")
    for token in tokens.findall(expression):
        if token.isspace():
            continue
        if function_pending and token != "(":
            raise ValueError("a function name needs a parenthesized argument")
        if operand_needed and token in {"+", "-"}:
            continue
        if operand_needed and token == "(":
            depth += 1
            function_pending = False
        elif operand_needed and token in FUNCTIONS:
            function_pending = True
        elif operand_needed and (token in symbols or re.fullmatch(NUMBER, token)):
            if token not in symbols and not math.isfinite(float(token)):
                raise ValueError("nonfinite numeric literal in expression")
            operand_needed = False
        elif not operand_needed and token == ")" and depth:
            depth -= 1
        elif not operand_needed and token in {"+", "-", "*", "/", "^"}:
            operand_needed = True
        else:
            raise ValueError(f"unexpected expression token {token!r}")
    if operand_needed or depth or function_pending:
        raise ValueError("incomplete or unbalanced expression")


def checked_model(raw, parameter):
    """Admit scalar arithmetic expressions and literal controls before engine loading."""
    if len(raw) > 32768:
        raise ValueError("model exceeds 32 KiB")
    states, equations, parameters, initial, options = [], [], {}, {}, {}
    numerical_source = []
    ended = False
    for line in raw.decode("ascii").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if len(line) > 200 or ended:
            raise ValueError("oversized declaration or content after done")
        if line.startswith("@") and all(re.fullmatch(
            rf"\s*(?:(?:xp|yp)\s*=\s*{NAME}|(?:xlo|xhi|ylo|yhi)\s*=\s*[+-]?{NUMBER})\s*",
            field) for field in line[1:].split(",")):
            continue
        numerical_source.append(line)
        if line == "done":
            ended = True
            continue
        derivative = re.fullmatch(rf"({NAME})'\s*=\s*(.+)", line)
        if derivative:
            states.append(derivative[1])
            equations.append(derivative[2])
            continue
        declaration = re.fullmatch(r"(par\s+|init\s+|@\s*)(.+)", line)
        if not declaration:
            raise ValueError("expected par, init, derivative, RK4 settings or done")
        kind = declaration[1].strip()
        fields = {"par": parameters, "init": initial, "@": options}[kind]
        for field in declaration[2].split(","):
            item = re.fullmatch(rf"\s*({NAME})\s*=\s*([+-]?{NUMBER}|rungekutta)\s*", field)
            if not item or item[1] in fields:
                raise ValueError("expected a unique field with a literal value")
            name, literal = item.groups()
            if literal == "rungekutta":
                if kind != "@" or name != "meth":
                    raise ValueError("the method literal belongs in @ meth")
                fields[name] = literal
            else:
                fields[name] = float(literal)
                if not math.isfinite(fields[name]):
                    raise ValueError("nonfinite model constant")
    symbols = states + list(parameters)
    if (not ended or not 1 <= len(states) <= 128 or len(parameters) > 32
            or len(set(symbols)) != len(symbols) or set(symbols) & (FUNCTIONS | {"t"})
            or set(initial) != set(states) or (parameter is not None and parameter not in parameters)):
        raise ValueError("expected distinct states and parameters, an IC per state and any requested sweep parameter to be declared")
    if (set(options) != {"meth", "dt", "total"} or options["meth"] != "rungekutta"
            or options["dt"] <= 0 or options["total"] <= 0):
        raise ValueError("give positive total and dt, and meth=rungekutta")
    steps = options["total"] / options["dt"]
    if not 1 <= steps <= 8000 or abs(steps - round(steps)) > 1e-8:
        raise ValueError("expected an integral 1–8000 RK4 steps")
    for expression in equations:
        check_expression(expression, set(symbols) | {"t"})
    return states, options, "\n".join(numerical_source) + "\n"
