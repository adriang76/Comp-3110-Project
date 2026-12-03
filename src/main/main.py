from .normalize import normalize_file


def main():
    original_file = "dataset/original/example.java"
    modified_file = "dataset/modified/example.java"

    # normalizes both files
    original_lines = normalize_file(original_file)
    modified_lines = normalize_file(modified_file)

    # prints normalized contents for now
    print("Original file:")
    for line in original_lines:
        print(line)

    print("\nModified file:")
    for line in modified_lines:
        print(line)


if __name__ == "__main__":
    main()
