"""Whale CEX Risk — LINK balinalarının borsaya transfer riski için erken uyarı paneli.

Veri: app/data/ (src/export_app_data.py). Skorlar walk-forward'un örneklem dışı tahminleridir;
her hafta yalnızca o haftadan önceki veriyle eğitilmiş modelden gelir.

Çalıştırma:  streamlit run app/streamlit_app.py
"""
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).parent / "data"
ETHERSCAN = "https://etherscan.io/address/"

FEATURE_NAMES = {
    "dormancy_days": "Son LINK gönderiminden bu yana gün",
    "never_sent": "Hiç LINK göndermemiş",
    "bal_chg_1w": "Bakiye değişimi (1 hafta)",
    "bal_chg_4w": "Bakiye değişimi (4 hafta)",
    "cex_out_30d_ratio": "Son 30 günde borsaya gönderilen / bakiye",
    "cex_in_30d_ratio": "Son 30 günde borsadan çekilen / bakiye",
    "days_since_cex_send": "Borsaya son gönderimden bu yana gün",
    "tx_last_week": "Son 7 gündeki transfer sayısı",
    "tx_z": "İşlem hızı anomalisi (z-skoru)",
    "counterparties_30d": "Son 30 günde karşı taraf sayısı",
    "stable_in_30d_ratio": "Son 30 günde stablecoin girişi / bakiye",
    "log_balance_usd": "Bakiye büyüklüğü (log $)",
    "rank": "Bakiye sırası",
    "is_proxy": "Proxy kontrat (Safe vb.)",
    "is_fund_otc": "Fon / OTC etiketi",
    "address_age_days": "Adres yaşı (gün)",
    "ret_7d": "LINK 7 günlük getiri",
    "ret_30d": "LINK 30 günlük getiri",
    "vol_30d": "LINK 30 günlük oynaklık",
}
CATEGORY_NAMES = {"whale": "Balina", "whale_proxy": "Balina (proxy kontrat)", "fund": "Fon", "otc": "OTC"}

st.set_page_config(page_title="Whale CEX Risk", page_icon="🐋", layout="wide")


@st.cache_data
def load():
    scores = pd.read_parquet(DATA / "scores.parquet")
    shap = pd.read_parquet(DATA / "shap.parquet")
    balances = pd.read_parquet(DATA / "balances.parquet")
    weekly = pd.read_parquet(DATA / "weekly.parquet")
    for df in (scores, shap, balances, weekly):
        df["week"] = pd.to_datetime(df.week)
    scores["kategori"] = scores.category.map(CATEGORY_NAMES).fillna(scores.category)
    return scores, shap, balances, weekly


scores, shap, balances, weekly = load()
weeks = sorted(scores.week.unique(), reverse=True)

st.title("🐋 LINK Balinaları: Borsaya Transfer Riski")
st.caption(
    "Her hafta, LINK'in en büyük 1.000 sahibinin önümüzdeki 7 gün içinde bakiyesinin ≥%20'sini ve "
    "≥100.000 $ değerinde LINK'i bir borsaya gönderme olasılığı. Skorlar örneklem dışıdır: her hafta "
    "yalnızca o haftadan önceki veriyle eğitilmiş modelden gelir (Temmuz 2023 – Aralık 2024). "
    "Bu bir satış tahmini değil, borsaya transfer riskidir; DEX'te yapılan satışlar kapsam dışıdır "
    "(Mart 2024 pilotunda borsa transfer hacminin ~%3'ü). Yatırım tavsiyesi değildir."
)

tab_rank, tab_wallet, tab_market, tab_model = st.tabs(
    ["Risk sıralaması", "Cüzdan detayı", "Piyasa görünümü", "Model performansı"])

# --- Risk sıralaması ---------------------------------------------------------------------
with tab_rank:
    c1, c2 = st.columns([1, 2])
    week = c1.selectbox("Hafta (başlangıç)", weeks, format_func=lambda d: f"{d:%d.%m.%Y}")
    top_n = c2.slider("Gösterilecek balina sayısı", 10, 200, 50, step=10)

    wk = scores[scores.week == week].sort_values("risk", ascending=False).reset_index(drop=True)
    w = weekly.set_index("week").loc[week]
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Beklenen gönderici", f"{w.expected_senders:.1f}", help="1.000 balinanın risk skorlarının toplamı")
    m2.metric("Gerçekleşen gönderici", int(w.actual_senders))
    m3.metric("İlk 50'de isabet", f"%{100 * w.precision_at_50:.0f}",
              help="Bu hafta en riskli 50 balinadan kaçı gerçekten borsaya gönderdi")
    m4.metric("LINK fiyatı (hafta başı)", f"${w.link_close:.2f}")

    table = wk.head(top_n).assign(
        sira=lambda d: d.index + 1,
        risk_yuzde=lambda d: 100 * d.risk,
        adres=lambda d: ETHERSCAN + d.address,
        gerceklesti=lambda d: d.label.map({1: "✅ Evet", 0: "—"}),
    )
    st.dataframe(
        table[["sira", "adres", "risk_yuzde", "balance", "balance_usd", "kategori",
               "days_since_cex_send", "gerceklesti", "cex_sent_link"]],
        hide_index=True, use_container_width=True, height=min(38 * (top_n + 1), 700),
        column_config={
            "sira": st.column_config.NumberColumn("Sıra", width="small"),
            "adres": st.column_config.LinkColumn("Adres (Etherscan)", display_text=r"https://etherscan.io/address/(0x.{8})"),
            "risk_yuzde": st.column_config.ProgressColumn("Risk", format="%.1f%%", min_value=0, max_value=100),
            "balance": st.column_config.NumberColumn("Bakiye (LINK)", format="%,.0f"),
            "balance_usd": st.column_config.NumberColumn("Bakiye ($)", format="$%,.0f"),
            "kategori": "Tür",
            "days_since_cex_send": st.column_config.NumberColumn("Borsaya son gönderim (gün önce)"),
            "gerceklesti": "7 günde borsaya gönderdi mi?",
            "cex_sent_link": st.column_config.NumberColumn("Gönderilen (LINK)", format="%,.0f"),
        },
    )
    st.caption("Borsaya son gönderim süresi veri başlangıcına (Ekim 2022) kadar sayılır; o tarihten beri "
               "hiç göndermemiş cüzdanlarda bu tarihe kadarki süre gösterilir.")

# --- Cüzdan detayı -----------------------------------------------------------------------
with tab_wallet:
    default = scores[scores.week == weeks[0]].nlargest(1, "risk").address.iloc[0]
    query = st.text_input("Cüzdan adresi", value=default).strip().lower()
    hist = scores[scores.address == query].sort_values("week")
    if hist.empty:
        st.warning("Bu adres, Temmuz 2023 – Aralık 2024 arasında hiçbir hafta balina evreninde (ilk 1.000) yer almıyor.")
    else:
        info = hist.iloc[-1]
        st.markdown(f"**[{query}]({ETHERSCAN}{query})** · {info.kategori}"
                    + (f" · {info['name']}" if isinstance(info["name"], str) and info["name"] else ""))
        k1, k2, k3 = st.columns(3)
        k1.metric("Evrende bulunduğu hafta", len(hist))
        k2.metric("Borsaya gönderdiği hafta", int(hist.label.sum()))
        k3.metric("Ortalama risk", f"%{100 * hist.risk.mean():.1f}")

        base = alt.Chart(hist).encode(x=alt.X("week:T", title=None))
        risk_line = base.mark_line(point=False).encode(
            y=alt.Y("risk:Q", title="Risk skoru", axis=alt.Axis(format="%")),
            tooltip=[alt.Tooltip("week:T", title="Hafta"), alt.Tooltip("risk:Q", format=".1%", title="Risk")])
        sent = base.transform_filter("datum.label == 1").mark_point(filled=True, size=70, color="#d62728").encode(
            y="risk:Q", tooltip=[alt.Tooltip("week:T", title="Hafta"),
                                 alt.Tooltip("cex_sent_link:Q", format=",.0f", title="Borsaya gönderilen LINK")])
        st.altair_chart((risk_line + sent).properties(height=240, title="Risk skoru (kırmızı: 7 gün içinde borsaya gönderdi)"),
                        use_container_width=True)

        bal = balances[balances.address == query]
        st.altair_chart(
            alt.Chart(bal).mark_area(opacity=0.5).encode(
                x=alt.X("week:T", title=None), y=alt.Y("balance:Q", title="LINK"),
                tooltip=[alt.Tooltip("week:T", title="Hafta"), alt.Tooltip("balance:Q", format=",.0f", title="Bakiye")])
            .properties(height=180, title="Bakiye (hafta başı)"), use_container_width=True)

        st.subheader("Bu haftanın riski neden böyle? (SHAP)")
        sel_week = st.selectbox("Hafta", list(hist.week[::-1]), format_func=lambda d: f"{d:%d.%m.%Y}",
                                key="shap_week")
        row = shap[(shap.address == query) & (shap.week == sel_week)]
        if row.empty:
            st.info("Bu hafta için açıklama bulunamadı.")
        else:
            contrib = (row.filter(like="shap_").iloc[0].rename(lambda c: c[5:]).to_frame("katki")
                       .assign(ozellik=lambda d: d.index.map(FEATURE_NAMES),
                               deger=lambda d: hist.set_index("week").loc[sel_week].reindex(d.index).values))
            contrib = contrib.reindex(contrib.katki.abs().sort_values(ascending=False).index).head(8)
            st.altair_chart(
                alt.Chart(contrib.reset_index(drop=True)).mark_bar().encode(
                    x=alt.X("katki:Q", title="Risk skoruna katkı"),
                    y=alt.Y("ozellik:N", sort=None, title=None, axis=alt.Axis(labelLimit=320)),
                    color=alt.condition("datum.katki > 0", alt.value("#d62728"), alt.value("#1f77b4")),
                    tooltip=[alt.Tooltip("ozellik:N", title="Özellik"), alt.Tooltip("deger:Q", format=",.3g", title="Değer"),
                             alt.Tooltip("katki:Q", format="+.3f", title="Katkı")])
                .properties(height=260), use_container_width=True)
            st.caption("Kırmızı çubuklar riski artıran, mavi çubuklar azaltan etkenlerdir. Katkılar, kalibrasyon "
                       "öncesi model skoruna göredir; sıralama ve yön kalibre skorla aynıdır.")

# --- Piyasa görünümü ---------------------------------------------------------------------
with tab_market:
    wl = weekly.melt(id_vars=["week"], value_vars=["expected_senders", "actual_senders"],
                     var_name="seri", value_name="sayi")
    wl["seri"] = wl.seri.map({"expected_senders": "Beklenen (model)", "actual_senders": "Gerçekleşen"})
    senders = alt.Chart(wl).mark_line().encode(
        x=alt.X("week:T", title=None), y=alt.Y("sayi:Q", title="Borsaya gönderen balina sayısı"),
        color=alt.Color("seri:N", title=None, legend=alt.Legend(orient="top")),
        tooltip=[alt.Tooltip("week:T", title="Hafta"), "seri:N", alt.Tooltip("sayi:Q", format=".1f", title="Sayı")])
    price = alt.Chart(weekly).mark_line(color="#7f7f7f", strokeDash=[4, 3]).encode(
        x="week:T", y=alt.Y("link_close:Q", title="LINK fiyatı ($)"),
        tooltip=[alt.Tooltip("week:T", title="Hafta"), alt.Tooltip("link_close:Q", format="$.2f", title="Fiyat")])
    st.altair_chart(alt.layer(senders, price).resolve_scale(y="independent")
                    .properties(height=320, title="Haftalık beklenen ve gerçekleşen borsa göndericileri ile LINK fiyatı (kesikli)"),
                    use_container_width=True)
    st.caption("Fiyat etkisi analizinde, balina gönderimlerinin sonraki günlerin fiyatını öngördüğüne dair anlamlı "
               "bir kanıt bulunmadı. Balinalar ise yükselen piyasada daha sık borsaya gönderiyor: haftalık "
               "transfer oranı yükselişte (LINK 30 günde > +%15) %2,09, düşüşte (< −%15) %0,95. Fark denenen "
               "bütün 30 günlük rejim tanımlarında anlamlı; modelin başarısında ise rejimler arasında güvenilir "
               "bir fark yok.")

    st.altair_chart(
        alt.Chart(weekly).mark_bar(color="#2ca02c").encode(
            x=alt.X("week:T", title=None), y=alt.Y("precision_at_50:Q", title="İlk 50'de isabet", axis=alt.Axis(format="%")),
            tooltip=[alt.Tooltip("week:T", title="Hafta"), alt.Tooltip("precision_at_50:Q", format=".0%", title="İsabet")])
        .properties(height=200, title="Haftalık isabet: en riskli 50 balinadan gerçekten gönderenlerin oranı"),
        use_container_width=True)

# --- Model performansı -------------------------------------------------------------------
with tab_model:
    st.markdown("""
**Walk-forward validasyon** (18 test ayı, Temmuz 2023 – Aralık 2024, 78.000 örneklem dışı tahmin).
Her ay, model yalnızca o aydan önceki veriyle yeniden eğitildi; eğitim ile test arasında 1 haftalık boşluk bırakıldı.

| Model | PR-AUC | İlk 50'de isabet | İlk 50'nin yakaladığı pozitifler | Beklenmedik transferler* |
|---|---:|---:|---:|---:|
| Rastgele seçim | 0,017 | %1,7 | — | — |
| Kural: son 30 günde borsaya gönderen | 0,239 | %13,2 | %43,5 | %0,1 |
| Logistic Regression | 0,308 | %16,4 | %53,0 | %18,1 |
| **Random Forest (kalibre)** | **0,329** | **%17,8** | **%56,7** | **%23,2** |
| LightGBM (ayarlı) | 0,319 | %17,8 | %56,9 | %26,6 |

\\* Son 30 günde borsaya hiç göndermemiş balinaların borsa transferlerinden ilk 50'ye girenlerin oranı.

Random Forest'ın kurala üstünlüğü haftalara göre blok bootstrap ile anlamlı:
PR-AUC farkı **+0,090** [%95 GA: 0,070 – 0,109], isabet farkı **+4,6 puan** [3,3 – 5,9].

**Hiperparametre ayarı** (her ay eğitim penceresinin son 8 haftasında, test ayına bakmadan) başarıyı artırmadı:
ayarlı Random Forest ve ayarlı LightGBM, varsayılan Random Forest'tan istatistiksel olarak ayırt edilemedi.
Bu yüzden panel, parametreleri önceden sabitlenmiş varsayılan Random Forest'ı kullanıyor.

**Eğitimde hiç görülmemiş balinalarda** da model kuralın iki katı başarılı (PR-AUC 0,347'ye karşı 0,173):
başarı belirli adresleri tanımaktan değil, davranış kalıplarından geliyor.

**Sıkı sızıntı testi:** Borsa cüzdanı ve yatırma adresi sınıflandırması her test ayı için yalnızca o tarihe
kadar bilinen bilgiyle baştan yapıldığında, aynı balina-haftalarda PR-AUC 0,326'dan 0,317'ye iniyor:
fark **−0,009** [%95 GA: −0,031; +0,012], anlamlı değil. Yani sonuçlar, sınıflandırmada geleceğe
bakılmasından kaynaklanmıyor.
""")
    DOCS = "https://github.com/OzanSanlii/whale-cex-risk/blob/main/docs/"
    st.caption(
        "Ayrıntılar ve sınırlamalar: "
        + " · ".join(f"[{n}]({DOCS}{f})" for n, f in [
            ("Model sonuçları", "model_sonuclari.md"), ("Fiyat etkisi", "fiyat_etkisi.md"),
            ("Piyasa rejimi", "rejim_analizi.md"), ("Sıkı sızıntı testi", "siki_sizinti_testi.md"),
            ("DEX pilotu", "dex_pilotu.md")]))
