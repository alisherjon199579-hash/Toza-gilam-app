package uz.tozagilam.yuzbonus;

public class Customer {
    public long id;
    public String name;
    public String phone;
    public float[] embedding;
    public int bonusBalance;
    public long lastBonusAt; // 0 = hali bonus berilmagan

    public Customer(long id, String name, String phone, float[] embedding, int bonusBalance, long lastBonusAt) {
        this.id = id;
        this.name = name;
        this.phone = phone;
        this.embedding = embedding;
        this.bonusBalance = bonusBalance;
        this.lastBonusAt = lastBonusAt;
    }
}
