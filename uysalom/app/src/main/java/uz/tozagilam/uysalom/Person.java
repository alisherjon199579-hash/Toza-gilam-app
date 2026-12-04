package uz.tozagilam.uysalom;

public class Person {
    public long id;
    public String name;
    public float[] embedding;
    public String audioPath; // null bo'lsa, TTS ishlatiladi
    public long lastGreetedAt; // 0 = hali salomlashilmagan

    public Person(long id, String name, float[] embedding, String audioPath, long lastGreetedAt) {
        this.id = id;
        this.name = name;
        this.embedding = embedding;
        this.audioPath = audioPath;
        this.lastGreetedAt = lastGreetedAt;
    }
}
