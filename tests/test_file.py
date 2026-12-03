from src.main.normalize import normalize_file

files = [
    "strings.java",
    "characters.java",
    "comments.java",
    "whitespace.java",
    "mixed.java",
    "multiline_strings.java"
]

for filename in files:
    file_path = f"tests/normalization_samples/{filename}"

    print(f"\n{'=' * 20} {filename} {'=' * 20}")

    result = normalize_file(file_path)

    for line in result:
        print(line)
