public class Counter {
    private int count = 0;
    private int limit = 100;
    public Counter() {
        count = 0;
    }
    public int getCount() {
        return count;
    }
    public void increment() {
        count += 1;
    }
}
