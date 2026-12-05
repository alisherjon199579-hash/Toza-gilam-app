package uz.uykassa.app;

import android.app.AlertDialog;
import android.app.DatePickerDialog;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import java.text.NumberFormat;
import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;
import java.util.Locale;

/**
 * Uy kassasi — shaxsiy kirim-chiqim hisobi.
 * Ikki bo'lim: "Kassa" (tranzaksiyalar ro'yxati va qo'shish) va "Hisobot" (oylik kirim-chiqim, toifalar bo'yicha).
 * Hammasi shu qurilmada, SQLite'da, internetsiz ishlaydi.
 */
public class MainActivity extends android.app.Activity {

    private KassaDb db;
    private SharedPreferences prefs;
    private LinearLayout root;
    private LinearLayout content;
    private Button tabKassaBtn, tabHisobotBtn;
    private int activeTab = 0; // 0 = Kassa, 1 = Hisobot
    private Calendar reportMonth = Calendar.getInstance();
    private final NumberFormat nf = NumberFormat.getInstance(Locale.forLanguageTag("ru-RU"));

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        db = new KassaDb(this);
        prefs = getSharedPreferences("uykassa", MODE_PRIVATE);

        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);

        LinearLayout tabs = new LinearLayout(this);
        tabs.setOrientation(LinearLayout.HORIZONTAL);
        tabKassaBtn = new Button(this);
        tabKassaBtn.setText("Kassa");
        tabHisobotBtn = new Button(this);
        tabHisobotBtn.setText("Hisobot");
        LinearLayout.LayoutParams tp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f);
        tabKassaBtn.setLayoutParams(tp);
        tabHisobotBtn.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        tabKassaBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { activeTab = 0; render(); }
        });
        tabHisobotBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { activeTab = 1; render(); }
        });
        tabs.addView(tabKassaBtn);
        tabs.addView(tabHisobotBtn);
        root.addView(tabs);

        content = new LinearLayout(this);
        content.setOrientation(LinearLayout.VERTICAL);
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1f));

        setContentView(root);
        render();
    }

    private double initialBalance() {
        return prefs.getFloat("initial", 0f);
    }

    private String fmt(double v) {
        return nf.format(Math.round(v));
    }

    private void render() {
        content.removeAllViews();
        tabKassaBtn.setBackgroundColor(activeTab == 0 ? Color.parseColor("#0f766e") : Color.LTGRAY);
        tabKassaBtn.setTextColor(activeTab == 0 ? Color.WHITE : Color.BLACK);
        tabHisobotBtn.setBackgroundColor(activeTab == 1 ? Color.parseColor("#0f766e") : Color.LTGRAY);
        tabHisobotBtn.setTextColor(activeTab == 1 ? Color.WHITE : Color.BLACK);
        if (activeTab == 0) renderKassa();
        else renderHisobot();
    }

    // ---------------------------------------------------------------- KASSA

    private void renderKassa() {
        int pad = dp(12);

        TextView balanceLbl = new TextView(this);
        double bal = db.totalBalance(initialBalance());
        balanceLbl.setText("Joriy qoldiq: " + fmt(bal) + " so'm");
        balanceLbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        balanceLbl.setTypeface(null, Typeface.BOLD);
        balanceLbl.setPadding(pad, pad, pad, 0);
        content.addView(balanceLbl);

        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(pad, pad / 2, pad, pad / 2);
        Button addBtn = new Button(this);
        addBtn.setText("+ Yangi yozuv");
        addBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { showAddDialog(); }
        });
        Button initBtn = new Button(this);
        initBtn.setText("Boshlang'ich qoldiq");
        initBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { showInitialDialog(); }
        });
        row.addView(addBtn);
        row.addView(initBtn);
        content.addView(row);

        final List<KassaDb.Entry> entries = db.all();
        ListView list = new ListView(this);
        List<String> rows = new ArrayList<String>();
        for (KassaDb.Entry e : entries) {
            String sign = e.income > 0 ? ("+" + fmt(e.income)) : ("-" + fmt(e.expense));
            String desc = (e.desc == null || e.desc.length() == 0) ? "" : (" — " + e.desc);
            rows.add(e.date + "  [" + e.category + "]" + desc + "\n" + sign + " so'm");
        }
        if (rows.isEmpty()) rows.add("Hali yozuv yo'q. \"+ Yangi yozuv\" tugmasini bosing.");
        list.setAdapter(new ArrayAdapter<String>(this, android.R.layout.simple_list_item_1, rows));
        if (!entries.isEmpty()) {
            list.setOnItemLongClickListener(new android.widget.AdapterView.OnItemLongClickListener() {
                public boolean onItemLongClick(android.widget.AdapterView<?> p, View v, final int pos, long id) {
                    final KassaDb.Entry e = entries.get(pos);
                    new AlertDialog.Builder(MainActivity.this)
                            .setTitle("O'chirish")
                            .setMessage(e.date + " — " + e.category + "\nBu yozuvni o'chirasizmi?")
                            .setPositiveButton("O'chirish", new android.content.DialogInterface.OnClickListener() {
                                public void onClick(android.content.DialogInterface d, int w) {
                                    db.delete(e.id);
                                    render();
                                }
                            })
                            .setNegativeButton("Bekor qilish", null)
                            .show();
                    return true;
                }
            });
        }
        content.addView(list, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    private void showInitialDialog() {
        final EditText et = new EditText(this);
        et.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        et.setText(String.valueOf((long) initialBalance()));
        et.setHint("Boshlang'ich qoldiq (so'm)");
        int pad = dp(16);
        et.setPadding(pad, pad, pad, pad);
        new AlertDialog.Builder(this)
                .setTitle("Boshlang'ich qoldiq")
                .setView(et)
                .setPositiveButton("Saqlash", new android.content.DialogInterface.OnClickListener() {
                    public void onClick(android.content.DialogInterface d, int w) {
                        double v = parseNum(et.getText().toString());
                        prefs.edit().putFloat("initial", (float) v).apply();
                        render();
                    }
                })
                .setNegativeButton("Bekor qilish", null)
                .show();
    }

    private void showAddDialog() {
        final Context ctx = this;
        ScrollView sc = new ScrollView(this);
        LinearLayout form = new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(16);
        form.setPadding(pad, pad, pad, pad);

        final Calendar cal = Calendar.getInstance();
        final Button dateBtn = new Button(this);
        dateBtn.setText(dateStr(cal));
        dateBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                new DatePickerDialog(ctx, new DatePickerDialog.OnDateSetListener() {
                    public void onDateSet(android.widget.DatePicker view, int y, int m, int d) {
                        cal.set(y, m, d);
                        dateBtn.setText(dateStr(cal));
                    }
                }, cal.get(Calendar.YEAR), cal.get(Calendar.MONTH), cal.get(Calendar.DAY_OF_MONTH)).show();
            }
        });
        form.addView(label("Sana:"));
        form.addView(dateBtn);

        final EditText descEt = new EditText(this);
        descEt.setHint("Tavsif (masalan: bozor, svet)");
        form.addView(label("Tavsif:"));
        form.addView(descEt);

        final Spinner catSp = new Spinner(this);
        catSp.setAdapter(new ArrayAdapter<String>(this, android.R.layout.simple_spinner_dropdown_item, KassaDb.TOIFALAR));
        form.addView(label("Toifa:"));
        form.addView(catSp);

        final EditText kirimEt = new EditText(this);
        kirimEt.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        kirimEt.setHint("0");
        form.addView(label("Kirim (so'm):"));
        form.addView(kirimEt);

        final EditText chiqimEt = new EditText(this);
        chiqimEt.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        chiqimEt.setHint("0");
        form.addView(label("Chiqim (so'm):"));
        form.addView(chiqimEt);

        sc.addView(form);

        new AlertDialog.Builder(this)
                .setTitle("Yangi yozuv")
                .setView(sc)
                .setPositiveButton("Saqlash", new android.content.DialogInterface.OnClickListener() {
                    public void onClick(android.content.DialogInterface d, int w) {
                        double kirim = parseNum(kirimEt.getText().toString());
                        double chiqim = parseNum(chiqimEt.getText().toString());
                        if (kirim == 0 && chiqim == 0) {
                            Toast.makeText(ctx, "Kirim yoki chiqim summasini kiriting", Toast.LENGTH_SHORT).show();
                            return;
                        }
                        String date = String.format(Locale.US, "%04d-%02d-%02d",
                                cal.get(Calendar.YEAR), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.DAY_OF_MONTH));
                        db.insert(date, descEt.getText().toString(), (String) catSp.getSelectedItem(), kirim, chiqim);
                        render();
                    }
                })
                .setNegativeButton("Bekor qilish", null)
                .show();
    }

    // -------------------------------------------------------------- HISOBOT

    private void renderHisobot() {
        int pad = dp(12);
        ScrollView sc = new ScrollView(this);
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("Oylik hisobot");
        title.setTypeface(null, Typeface.BOLD);
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 18);
        body.addView(title);

        LinearLayout monthRow = new LinearLayout(this);
        monthRow.setOrientation(LinearLayout.HORIZONTAL);
        monthRow.setGravity(Gravity.CENTER_VERTICAL);
        Button prev = new Button(this);
        prev.setText("‹");
        prev.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { reportMonth.add(Calendar.MONTH, -1); render(); }
        });
        final TextView monthLbl = new TextView(this);
        String[] oylar = {"Yanvar", "Fevral", "Mart", "Aprel", "May", "Iyun", "Iyul", "Avgust", "Sentabr", "Oktabr", "Noyabr", "Dekabr"};
        monthLbl.setText(oylar[reportMonth.get(Calendar.MONTH)] + " " + reportMonth.get(Calendar.YEAR));
        monthLbl.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        monthLbl.setGravity(Gravity.CENTER);
        monthLbl.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        Button next = new Button(this);
        next.setText("›");
        next.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { reportMonth.add(Calendar.MONTH, 1); render(); }
        });
        monthRow.addView(prev);
        monthRow.addView(monthLbl);
        monthRow.addView(next);
        body.addView(monthRow);

        Calendar start = (Calendar) reportMonth.clone();
        start.set(Calendar.DAY_OF_MONTH, 1);
        Calendar end = (Calendar) start.clone();
        end.add(Calendar.MONTH, 1);
        end.add(Calendar.DAY_OF_MONTH, -1);
        String from = ymd(start), to = ymd(end);

        List<KassaDb.Entry> monthEntries = db.inRange(from, to);
        double monthIncome = 0, monthExpense = 0;
        java.util.Map<String, double[]> byCat = new java.util.LinkedHashMap<String, double[]>();
        for (String c : KassaDb.TOIFALAR) byCat.put(c, new double[]{0, 0});
        for (KassaDb.Entry e : monthEntries) {
            monthIncome += e.income;
            monthExpense += e.expense;
            double[] a = byCat.get(e.category);
            if (a == null) { a = new double[]{0, 0}; byCat.put(e.category, a); }
            a[0] += e.income;
            a[1] += e.expense;
        }

        body.addView(kpi("Joriy umumiy qoldiq (kassada hozir):", fmt(db.totalBalance(initialBalance())) + " so'm", true));
        body.addView(kpi("Shu oy jami kirim:", fmt(monthIncome) + " so'm", false));
        body.addView(kpi("Shu oy jami chiqim:", fmt(monthExpense) + " so'm", false));
        body.addView(kpi("Shu oy sof natija:", fmt(monthIncome - monthExpense) + " so'm", false));

        TextView catTitle = new TextView(this);
        catTitle.setText("\nToifalar bo'yicha (chiqim kattadan kichikka):");
        catTitle.setTypeface(null, Typeface.BOLD);
        catTitle.setPadding(0, dp(12), 0, dp(4));
        body.addView(catTitle);

        List<java.util.Map.Entry<String, double[]>> list = new ArrayList<java.util.Map.Entry<String, double[]>>(byCat.entrySet());
        java.util.Collections.sort(list, new java.util.Comparator<java.util.Map.Entry<String, double[]>>() {
            public int compare(java.util.Map.Entry<String, double[]> a, java.util.Map.Entry<String, double[]> b) {
                return Double.compare(b.getValue()[1], a.getValue()[1]);
            }
        });
        for (java.util.Map.Entry<String, double[]> e : list) {
            if (e.getValue()[0] == 0 && e.getValue()[1] == 0) continue;
            TextView row = new TextView(this);
            String share = monthExpense > 0 ? (" (" + Math.round(e.getValue()[1] / monthExpense * 100) + "%)") : "";
            row.setText(e.getKey() + ":  kirim " + fmt(e.getValue()[0]) + "   chiqim " + fmt(e.getValue()[1]) + share);
            row.setPadding(0, dp(4), 0, dp(4));
            body.addView(row);
        }
        if (monthEntries.isEmpty()) {
            TextView empty = new TextView(this);
            empty.setText("\nBu oyda hali yozuv yo'q.");
            body.addView(empty);
        }

        sc.addView(body);
        content.addView(sc, new LinearLayout.LayoutParams(-1, 0, 1f));
    }

    private View kpi(String label, String value, boolean big) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setPadding(0, dp(4), 0, dp(4));
        TextView l = new TextView(this);
        l.setText(label);
        l.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView v = new TextView(this);
        v.setText(value);
        v.setTypeface(null, Typeface.BOLD);
        if (big) v.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        row.addView(l);
        row.addView(v);
        return row;
    }

    private TextView label(String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setPadding(0, dp(8), 0, dp(2));
        return t;
    }

    private String dateStr(Calendar c) {
        return String.format(Locale.US, "%04d-%02d-%02d", c.get(Calendar.YEAR), c.get(Calendar.MONTH) + 1, c.get(Calendar.DAY_OF_MONTH));
    }

    private String ymd(Calendar c) {
        return dateStr(c);
    }

    private double parseNum(String s) {
        if (s == null || s.trim().length() == 0) return 0;
        try {
            return Double.parseDouble(s.replace(",", ".").trim());
        } catch (NumberFormatException e) {
            return 0;
        }
    }

    private int dp(int v) {
        return (int) TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics());
    }
}
