# functions.py
def add(a, b):
    """Add two numbers together."""
    return a + b

def multiply(a, b):
    """Multiply two numbers."""
    return a * b

def fibonacci(n):
    """Generate the Fibonacci sequence up to n."""
    sequence = [0, 1]
    while sequence[-1] + sequence[-2] <= n:
        sequence.append(sequence[-1] + sequence[-2])
    return sequence

def analyze_text(text):
    """Analyze text and return statistics."""
    word_count = len(text.split())
    char_count = len(text)
    lines = text.count('\n') + 1
    return {
        "word_count": word_count,
        "character_count": char_count,
        "lines": lines
    }