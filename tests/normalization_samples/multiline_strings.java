public class MultilineStrings {
    public static void main(String[] args) {

        String message = """
            HELLO WORLD
                MULTIPLE SPACES
            PRESERVE THIS FORMATTING
            """;

        System.out.println(message);
    }
}
