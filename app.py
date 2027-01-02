from pathlib import Path
import streamlit as st
import sqlite3

DB_PATH = str(Path(__file__).with_name("regional_matching.db"))


def initialize_database():
    conn = sqlite3.connect(DB_PATH)

    conn.executescript("""
        CREATE TABLE IF NOT EXISTS user_preferences (
            preference_id INTEGER PRIMARY KEY,
            session_id TEXT,
            preferences_json TEXT,
            created_at TEXT
        );

        CREATE TABLE IF NOT EXISTS user_preference_items (
            item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            preference_id INTEGER NOT NULL,
            criterion TEXT NOT NULL,
            desired_score INTEGER NOT NULL,
            weight INTEGER NOT NULL,
            is_required INTEGER NOT NULL DEFAULT 0,
            UNIQUE(preference_id, criterion),
            FOREIGN KEY (preference_id)
                REFERENCES user_preferences(preference_id)
        );

        CREATE TABLE IF NOT EXISTS places (
            place_id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            prefecture TEXT,
            municipality TEXT,
            privacy INTEGER,
            freedom INTEGER,
            quietness INTEGER,
            interaction INTEGER,
            affordability INTEGER,
            accessibility INTEGER,
            source_url TEXT,
            verified_at TEXT,
            status TEXT DEFAULT 'unverified'
        );

        CREATE TABLE IF NOT EXISTS match_results (
            result_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            place_id INTEGER,
            score REAL,
            created_at TEXT,
            preference_id INTEGER,
            place_name TEXT,
            prefecture TEXT,
            municipality TEXT,
            FOREIGN KEY (place_id) REFERENCES places(place_id),
            FOREIGN KEY (preference_id)
                REFERENCES user_preferences(preference_id)
        );
    """)

    conn.execute("""
        INSERT OR IGNORE INTO user_preferences
        (preference_id, session_id, preferences_json, created_at)
        VALUES (1, 'demo_user', '{}', datetime('now', 'localtime'))
    """)

    criteria = [
        "privacy",
        "freedom",
        "quietness",
        "interaction",
        "affordability",
        "accessibility"
    ]

    for criterion in criteria:
        conn.execute("""
            INSERT OR IGNORE INTO user_preference_items
            (preference_id, criterion, desired_score, weight, is_required)
            VALUES (1, ?, 3, 3, 0)
        """, (criterion,))

    sample_places = [
        (
            "ひだまり図書室（架空）", "library", "サンプル県",
            "サンプル市", 5, 3, 5, 2, 4, 3
        ),
        (
            "みんなの交流ラウンジ（架空）", "community", "サンプル県",
            "サンプル市", 2, 4, 2, 5, 3, 4
        ),
        (
            "のんびり公園（架空）", "park", "サンプル県",
            "サンプル市", 4, 5, 4, 2, 5, 3
        )
    ]

    for place in sample_places:
        conn.execute("""
            INSERT INTO places (
                name, category, prefecture, municipality,
                privacy, freedom, quietness, interaction,
                affordability, accessibility, status
            )
            SELECT ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unverified'
            WHERE NOT EXISTS (
                SELECT 1 FROM places WHERE name = ?
            )
        """, (*place, place[0]))

    conn.commit()
    conn.close()


initialize_database()

st.set_page_config(
    page_title="地域環境マッチングAI",
    page_icon="🌿",
    layout="wide"
)

if not st.user.is_logged_in:
    st.title("🌿 地域環境マッチングAI")
    st.write("ご利用にはGoogleログインが必要です。")
    st.button("Googleでログイン", on_click=st.login)
    st.stop()

st.sidebar.button("ログアウト", on_click=st.logout)

st.title("🌿 地域環境マッチングAI")
st.write("あなたに合った地域環境を見つけるアプリです。")
st.caption("※登録されているサンプル施設は、動作確認用の架空データです。実在する施設ではありません。")

names = {
    "privacy": "プライバシー",
    "freedom": "自由度",
    "quietness": "静かさ",
    "interaction": "人との交流",
    "affordability": "費用の安さ",
    "accessibility": "アクセスの良さ"
}

def get_connection():
    return sqlite3.connect(DB_PATH)

menu = st.sidebar.radio(
    "メニュー",
    ["地域マッチング", "希望条件の設定", "場所の登録", "場所の管理", "検索履歴", "希望条件の分析"]
)

# 希望条件の設定
if menu == "希望条件の設定":

    st.header("希望条件の設定")
    st.write("あなたが希望する環境と、それぞれの重要度を設定できます。")

    conn = get_connection()

    preferences = conn.execute("""
        SELECT criterion, desired_score, weight, is_required
        FROM user_preference_items
        WHERE preference_id = 1
    """).fetchall()

    current = {
        criterion: (desired, weight, required)
        for criterion, desired, weight, required in preferences
    }

    with st.form("preference_form"):

        new_values = {}

        for criterion, label in names.items():

            desired, weight, required = current[criterion]

            st.subheader(label)

            new_desired = st.slider(
                f"{label}の希望スコア",
                1, 5, int(desired),
                key=f"desired_{criterion}"
            )

            new_weight = st.slider(
                f"{label}の重要度",
                1, 5, int(weight),
                key=f"weight_{criterion}"
            )

            new_required = st.checkbox(
                f"{label}を必須条件にする",
                value=bool(required),
                key=f"required_{criterion}"
            )

            new_values[criterion] = (
                new_desired,
                new_weight,
                new_required
            )

        submitted = st.form_submit_button("希望条件を保存する")

    if submitted:

        for criterion, (desired, weight, required) in new_values.items():

            conn.execute("""
                UPDATE user_preference_items
                SET desired_score = ?, weight = ?, is_required = ?
                WHERE preference_id = 1
                AND criterion = ?
            """, (desired, weight, int(required), criterion))

        conn.commit()
        st.success("希望条件を保存しました！")

    conn.close()


# 地域マッチング
elif menu == "地域マッチング":

    st.header("あなたの希望条件")

    conn = get_connection()

    preferences = conn.execute("""
        SELECT criterion, desired_score, weight, is_required
        FROM user_preference_items
        WHERE preference_id = 1
    """).fetchall()

    for criterion, desired, weight, required in preferences:
        status = "必須" if required else "任意"

        st.write(
            f"**{names[criterion]}**："
            f"{desired}/5（重要度 {weight}/5・{status}）"
        )

    if st.button("地域をマッチングする"):

        places = conn.execute("""
            SELECT place_id, name, prefecture, municipality,
                   privacy, freedom, quietness, interaction,
                   affordability, accessibility
            FROM places
        """).fetchall()

        required_preferences = [
            (criterion, desired)
            for criterion, desired, weight, required in preferences
            if required
        ]

        ranking = []

        for place in places:

            values = {
                "privacy": place[4],
                "freedom": place[5],
                "quietness": place[6],
                "interaction": place[7],
                "affordability": place[8],
                "accessibility": place[9]
            }

            # 必須条件に1つでも合わない場所は除外
            if any(
                values[criterion] != desired
                for criterion, desired in required_preferences
            ):
                continue

            total = 0
            total_weight = 0

            for criterion, desired, weight, required in preferences:

                difference = abs(desired - values[criterion])
                score = (5 - difference) / 5 * 100

                total += score * weight
                total_weight += weight

            if total_weight == 0:
                final_score = 0
            else:
                final_score = round(total / total_weight, 1)

            ranking.append((place, final_score))

        ranking.sort(key=lambda x: x[1], reverse=True)

        st.subheader("マッチング結果")

        if not ranking:
            st.write("条件に合う場所がありません")

        else:
            for i, (place, score) in enumerate(ranking, 1):

                st.metric(f"{i}位：{place[1]}", f"{score}%")
                st.caption(f"{place[2]}・{place[3]}")

                values = {
                    "privacy": place[4],
                    "freedom": place[5],
                    "quietness": place[6],
                    "interaction": place[7],
                    "affordability": place[8],
                    "accessibility": place[9]
                }

                good = []
                caution = []

                for criterion, desired, weight, required in preferences:
                    actual = values[criterion]
                    difference = abs(desired - actual)

                    if difference == 0:
                        good.append(
                            (weight, f"{names[criterion]}の希望にぴったり一致")
                        )
                    elif difference == 1:
                        good.append(
                            (weight, f"{names[criterion]}が希望に近い")
                        )
                    else:
                        caution.append(
                            (weight, f"{names[criterion]}は希望との差があります")
                        )

                good.sort(key=lambda x: x[0], reverse=True)
                caution.sort(key=lambda x: x[0], reverse=True)

                st.write("**おすすめ理由**")
                for weight, reason in good:
                    st.write("・" + reason)

                if caution:
                    st.write("**確認したい点**")
                    for weight, reason in caution:
                        st.write("・" + reason)

                st.divider()

                conn.execute("""
                    INSERT INTO match_results
                    (
                        session_id,
                        place_id,
                        score,
                        created_at,
                        preference_id,
                        place_name,
                        prefecture,
                        municipality
                    )
                    VALUES (
                        'user_001', ?, ?, datetime('now', 'localtime'),
                        1, ?, ?, ?
                    )
                """, (
                    place[0],
                    score,
                    place[1],
                    place[2],
                    place[3]
                ))

            conn.commit()

    conn.close()


# 場所の登録
elif menu == "場所の登録":

    st.header("新しい場所を登録")
    st.write("場所の基本情報と環境評価を入力してください。")

    with st.form("place_form"):

        place_name = st.text_input("場所の名前")

        category = st.selectbox(
            "カテゴリー",
            ["library", "nature", "community", "park", "other"]
        )

        prefecture = st.text_input("都道府県")
        municipality = st.text_input("市町村")
        source_url = st.text_input("情報源URL（任意）")

        st.subheader("環境評価")

        privacy = st.slider("プライバシー", 1, 5, 3)
        freedom = st.slider("自由度", 1, 5, 3)
        quietness = st.slider("静かさ", 1, 5, 3)
        interaction = st.slider("人との交流", 1, 5, 3)
        affordability = st.slider("費用の安さ", 1, 5, 3)
        accessibility = st.slider("アクセスの良さ", 1, 5, 3)

        submitted = st.form_submit_button("場所を登録する")

    if submitted:

        if not place_name.strip() or not prefecture.strip() or not municipality.strip():
            st.error("場所の名前・都道府県・市町村を入力してください。")

        else:
            conn = get_connection()

            conn.execute("""
                INSERT INTO places (
                    name, category, prefecture, municipality,
                    privacy, freedom, quietness, interaction,
                    affordability, accessibility, source_url, status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'unverified')
            """, (
                place_name.strip(),
                category,
                prefecture.strip(),
                municipality.strip(),
                privacy,
                freedom,
                quietness,
                interaction,
                affordability,
                accessibility,
                source_url.strip() or None
            ))

            conn.commit()
            conn.close()

            st.success("場所を登録しました！")
            st.info("登録した場所は未確認（unverified）として保存されています。")



# 場所の管理
elif menu == "場所の管理":

    st.header("登録した場所の管理")

    conn = get_connection()
    places = conn.execute("""
        SELECT place_id, name, category, prefecture, municipality,
               privacy, freedom, quietness, interaction,
               affordability, accessibility, source_url, status
        FROM places
        ORDER BY place_id
    """).fetchall()

    if not places:
        st.info("登録されている場所はありません。")

    else:
        place_options = {
            f"{p[1]}（{p[3] or ''}{p[4] or ''}）": p[0]
            for p in places
        }

        selected_name = st.selectbox(
            "編集する場所を選択してください",
            list(place_options.keys())
        )

        selected_id = place_options[selected_name]
        place = next(p for p in places if p[0] == selected_id)

        st.subheader("場所の情報を編集")

        with st.form("edit_place_form"):
            name = st.text_input("場所の名前", value=place[1])
            category = st.selectbox(
                "カテゴリー",
                ["library", "nature", "community", "park", "other"],
                index=["library", "nature", "community", "park", "other"].index(place[2])
                if place[2] in ["library", "nature", "community", "park", "other"] else 4
            )
            prefecture = st.text_input("都道府県", value=place[3] or "")
            municipality = st.text_input("市町村", value=place[4] or "")
            source_url = st.text_input("情報源URL", value=place[11] or "")

            st.write("環境評価")
            privacy = st.slider("プライバシー", 1, 5, int(place[5] or 3), key="edit_privacy")
            freedom = st.slider("自由度", 1, 5, int(place[6] or 3), key="edit_freedom")
            quietness = st.slider("静かさ", 1, 5, int(place[7] or 3), key="edit_quietness")
            interaction = st.slider("人との交流", 1, 5, int(place[8] or 3), key="edit_interaction")
            affordability = st.slider("費用の安さ", 1, 5, int(place[9] or 3), key="edit_affordability")
            accessibility = st.slider("アクセスの良さ", 1, 5, int(place[10] or 3), key="edit_accessibility")

            save_edit = st.form_submit_button("変更を保存")

        if save_edit:
            if not name.strip() or not prefecture.strip() or not municipality.strip():
                st.error("場所の名前・都道府県・市町村を入力してください。")
            else:
                conn.execute("""
                    UPDATE places
                    SET name=?, category=?, prefecture=?, municipality=?,
                        privacy=?, freedom=?, quietness=?, interaction=?,
                        affordability=?, accessibility=?, source_url=?
                    WHERE place_id=?
                """, (
                    name.strip(), category, prefecture.strip(), municipality.strip(),
                    privacy, freedom, quietness, interaction,
                    affordability, accessibility, source_url.strip() or None,
                    selected_id
                ))
                conn.commit()
                st.success("場所の情報を更新しました！")
                st.rerun()

        st.divider()
        st.subheader("場所を削除")
        st.warning("削除すると、この場所の登録情報がデータベースから削除されます。")

        confirm_delete = st.checkbox(
            f"「{place[1]}」を削除することを確認しました",
            key=f"confirm_delete_{selected_id}"
        )

        if st.button("この場所を削除する", disabled=not confirm_delete):
            st.write("削除対象ID:", selected_id)
            cursor = conn.execute(
                "DELETE FROM places WHERE place_id=?", (selected_id,)
            )
            conn.commit()
            st.write("削除件数:", cursor.rowcount)
            st.success("場所を削除しました。")
            st.rerun()

    conn.close()


# 検索履歴
elif menu == "検索履歴":

    st.header("検索履歴")

    conn = get_connection()

    history = conn.execute("""
        SELECT place_name, prefecture, municipality,
               score, created_at
        FROM match_results
        ORDER BY created_at DESC, score DESC
    """).fetchall()

    conn.close()

    if history:
        for name, prefecture, municipality, score, date in history:

            st.write(f"**{name or '削除済みの場所'}**")
            st.write(f"{prefecture or '所在地不明'}・{municipality or '所在地不明'}")
            st.metric("適合度", f"{score}%")
            st.caption(date)
            st.divider()
    else:
        st.info("検索履歴はありません。")


# 希望条件の分析
elif menu == "希望条件の分析":

    st.header("希望条件の分析")

    conn = get_connection()

    preferences = conn.execute("""
        SELECT criterion, desired_score, weight, is_required
        FROM user_preference_items
        WHERE preference_id = 1
        ORDER BY weight DESC
    """).fetchall()

    conn.close()

    for criterion, desired, weight, required in preferences:

        st.write(f"**{names[criterion]}**")
        st.progress(weight / 5)

        st.caption(
            f"希望スコア：{desired}/5　"
            f"重要度：{weight}/5"
        )
