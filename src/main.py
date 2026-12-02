import argparse
import json
import sys

KEYWORDS = {"struct", "const"}

def read_hex(text, i):
    n = len(text)
    j = i + 2
    while j < n:
        if text[j].isdigit() or text[j].lower() in "abcdef":
            j += 1
        else:
            break
    if j == i + 2:
        raise SyntaxError("Ошибка: после '0x' нет цифр")
    return int(text[i:j], 16), j

def read_word(text, i):
    n = len(text)
    j = i
    while j < n and text[j].isalpha() and text[j].isascii():
        j += 1
    word = text[i:j]
    if word in KEYWORDS:
        return (word.upper(), word), j
    return ("NAME", word), j

def read_string(text, i):
    n = len(text)
    j = i + 1
    while j < n and text[j] != "'":
        j += 1
    if j >= n:
        raise SyntaxError("Ошибка: незакрытая строка")
    return text[i + 1:j], j + 1

def skip_comment(text, i):
    n = len(text)
    while i < n and text[i] != "\n":
        i += 1
    return i

def read_symbol(text, i):
    ch = text[i]
    if ch in "{}[]=,;+()":
        return (ch, ch), i + 1
    if ch == "#" and i + 1 < len(text) and text[i + 1] == "[":
        return ("EXPR_START", "#["), i + 2
    raise SyntaxError(f"Непонятный символ '{ch}'")

def tokenize(text):
    tokens = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in " \t\r\n":
            i += 1
        elif ch == "\\":
            i = skip_comment(text, i)
        elif ch == "0" and i + 1 < n and text[i + 1] in "xX":
            val, i = read_hex(text, i)
            tokens.append(("NUMBER", val))
        elif ch == "'":
            val, i = read_string(text, i)
            tokens.append(("STRING", val))
        elif ch.isalpha() and ch.isascii():
            tok, i = read_word(text, i)
            tokens.append(tok)
        else:
            tok, i = read_symbol(text, i)
            tokens.append(tok)
    tokens.append(("EOF", None))
    return tokens

class TokenReader:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def peek(self):
        return self.tokens[self.pos]

    def next(self):
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def expect(self, expected_type):
        tok = self.peek()
        if tok[0] != expected_type:
            raise SyntaxError(
                f"Ожидался '{expected_type}', "
                f"а встретился '{tok[0]}'"
            )
        return self.next()

def parse_value(reader, constants):
    tok = reader.peek()
    typ = tok[0]
    val = tok[1]
    if typ == "NUMBER":
        reader.next()
        return val
    if typ == "STRING":
        reader.next()
        return val
    if typ == "NAME":
        reader.next()
        if val not in constants:
            raise SyntaxError(f"Неизвестная константа '{val}'")
        return constants[val]
    if typ == "EXPR_START":
        reader.next()
        res = parse_expr(reader, constants)
        reader.expect("]")
        return res
    if typ == "STRUCT":
        return parse_struct(reader, constants)
    raise SyntaxError(f"Ожидалось значение, а встретился '{typ}'")

def parse_field(reader, constants):
    name_tok = reader.expect("NAME")
    reader.expect("=")
    value = parse_value(reader, constants)
    return (name_tok[1], value)

def parse_struct(reader, constants):
    reader.expect("STRUCT")
    reader.expect("{")
    result = {}
    while True:
        if reader.peek()[0] == "}":
            break
        name, value = parse_field(reader, constants)
        if name in result:
            raise SyntaxError(f"Поле '{name}' уже объявлено")
        result[name] = value
        next_type = reader.peek()[0]
        if next_type == ",":
            reader.next()
            continue
        elif next_type == "}":
            break
        else:
            raise SyntaxError("Ожидалась ',' или '}'")
    reader.expect("}")
    return result

def parse_func(reader, constants, val):
    reader.expect("(")
    a = parse_expr(reader, constants)
    if val == "ord":
        reader.expect(")")
        if not isinstance(a, str) or len(a) != 1:
            raise SyntaxError("ord() ожидает 1 символ")
        return ord(a)
    reader.expect(",")
    b = parse_expr(reader, constants)
    reader.expect(")")
    if not (isinstance(a, int) and isinstance(b, int)):
        raise SyntaxError("max() ожидает числа")
    return max(a, b)

def parse_term(reader, constants):
    tok = reader.peek()
    typ = tok[0]
    val = tok[1]
    if typ == "NUMBER":
        reader.next()
        return val
    if typ == "NAME":
        reader.next()
        if val in ("ord", "max"):
            return parse_func(reader, constants, val)
        if val not in constants:
            raise SyntaxError(f"Неизвестная константа '{val}'")
        return constants[val]
    if typ == "(":
        reader.next()
        res = parse_expr(reader, constants)
        reader.expect(")")
        return res
    raise SyntaxError(f"Ожидалось слагаемое, а встретился '{typ}'")

def parse_expr(reader, constants):
    result = parse_term(reader, constants)
    while reader.peek()[0] == "+":
        reader.next()
        right = parse_term(reader, constants)
        result = result + right
    return result

def parse_const(reader, constants):
    reader.expect("CONST")
    name_tok = reader.expect("NAME")
    name = name_tok[1]
    reader.expect("=")
    value = parse_value(reader, constants)
    reader.expect(";")
    if name in constants:
        raise SyntaxError(f"Константа '{name}' уже была")
    constants[name] = value

def parse_program(reader):
    constants = {}
    result = None
    while reader.peek()[0] != "EOF":
        typ = reader.peek()[0]
        if typ == "CONST":
            parse_const(reader, constants)
        elif typ == "STRUCT":
            result = parse_struct(reader, constants)
        elif typ == "EXPR_START":
            reader.next()
            result = parse_expr(reader, constants)
            reader.expect("]")
        else:
            raise SyntaxError(f"Ожидалась конструкция, а не '{typ}'")
    if result is None:
        raise SyntaxError("Нет ни одного struct или выражения")
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", "-f", required=True)
    args = parser.parse_args()
    try:
        with open(args.file, "r", encoding="utf-8") as f:
            text = f.read()
    except Exception as e:
        print(f"Ошибка чтения: {e}", file=sys.stderr)
        sys.exit(1)
    try:
        tokens = tokenize(text)
        reader = TokenReader(tokens)
        result = parse_program(reader)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except SyntaxError as e:
        print(f"Синтаксическая ошибка: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
