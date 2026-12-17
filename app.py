from __future__ import annotations

import math
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, List, Sequence, Tuple

import streamlit as st


# ==========================================
# 1. Domain Models (領域模型與值物件)
# ==========================================

class FlowerColor(Enum):
    WHITE = "白色"
    YELLOW = "黃色"
    RED = "紅色"
    BLUE = "藍色"


@dataclass(frozen=True)
class FruitSpec:
    """單一水果規格值物件"""
    name: str
    min_nectar: int
    max_nectar: int

    @property
    def avg_nectar(self) -> float:
        return (self.min_nectar + self.max_nectar) / 2.0

    @property
    def display_label(self) -> str:
        if self.min_nectar == self.max_nectar:
            return f"{self.name} (固定 {self.min_nectar})"
        return f"{self.name} (均值 {self.avg_nectar:g})"


@dataclass(frozen=True)
class CalculationInput:
    """使用者輸入參數值物件"""
    color: FlowerColor
    custom_flower_name: str
    current_petals: int
    max_petals: int
    current_nectar: int
    target_nectar: int
    fruit_counts: Dict[str, int]
    pikmin_to_release: int = 0


@dataclass(frozen=True)
class CalculationRecord:
    """單次計算結果紀錄"""
    color: FlowerColor
    flower_name: str
    strategy_name: str
    current_petals: int
    max_petals: int
    current_nectar: int
    target_nectar: int
    pikmin_to_release: int
    expected_fruit_nectar: float
    nectar_to_feed: float
    petals_from_nectar: float
    petals_from_release: int
    petals_gained: float
    target_stop_petals: int
    petals_to_plant: int
    planting_seconds: int
    status: str  # NORMAL, NO_NEED, ENOUGH_SPACE, MULTI_ROUND
    note: str
    record_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))


# ==========================================
# 2. Registry Pattern (水果目錄註冊表)
# ==========================================

class FruitCatalog:
    """集中管理各花色對應的水果與精華區間"""

    _CATALOG: Dict[FlowerColor, Tuple[FruitSpec, ...]] = {
        FlowerColor.WHITE: (
            FruitSpec("萊姆 (Lime)", 2, 8),
            FruitSpec("奇異果 (Kiwi)", 13, 21),
            FruitSpec("青蘋果 (Green Apple)", 21, 56),
            FruitSpec("麝香葡萄 (Muscat grapes)", 41, 82),
            FruitSpec("哈密瓜 (Melon)", 61, 135),
        ),
        FlowerColor.YELLOW: (
            FruitSpec("金桔 (Kumquat)", 1, 3),
            FruitSpec("枇杷 (Loquat)", 8, 14),
            FruitSpec("檸檬 (Lemon)", 14, 36),
            FruitSpec("柳橙 (Orange)", 23, 53),
            FruitSpec("葡萄柚 (Grapefruit)", 60, 133),
        ),
        FlowerColor.RED: (
            FruitSpec("櫻桃 (Cherry)", 1, 2),
            FruitSpec("草莓 (Strawberry)", 4, 7),
            FruitSpec("無花果 (Fig)", 11, 21),
            FruitSpec("桃子 (Peach)", 20, 46),
            FruitSpec("蘋果 (Apple)", 23, 54),
            FruitSpec("西瓜 (Watermelon)", 58, 122),
        ),
        FlowerColor.BLUE: (
            FruitSpec("藍莓 (Blueberry)", 1, 1),
            FruitSpec("山竹 (Mangosteen)", 5, 10),
            FruitSpec("李子 (Plum)", 8, 21),
            FruitSpec("葡萄 (Grapes)", 37, 80),
        ),
    }

    @classmethod
    def get_fruits(cls, color: FlowerColor) -> Tuple[FruitSpec, ...]:
        return cls._CATALOG[color]


# ==========================================
# 3. Strategy Pattern (餵食倍率與花瓣來源策略)
# ==========================================

class FeedingStrategy(ABC):
    """精華轉花瓣的餵食策略介面"""

    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    @abstractmethod
    def petals_per_nectar(self) -> int:
        pass

    def convert_nectar_to_petals(self, nectar: float) -> float:
        return nectar * self.petals_per_nectar


class BudFeedingStrategy(FeedingStrategy):
    @property
    def name(self) -> str:
        return "花苞狀態 (1 精華 = 2 花瓣)"

    @property
    def petals_per_nectar(self) -> int:
        return 2


class NormalFeedingStrategy(FeedingStrategy):
    @property
    def name(self) -> str:
        return "葉子 / 花朵狀態 (1 精華 = 1 花瓣)"

    @property
    def petals_per_nectar(self) -> int:
        return 1


class PetalSource(ABC):
    """花瓣新增來源抽象介面，方便未來擴充其他獲得管道"""

    @abstractmethod
    def calculate_petals(self) -> float:
        pass


class NectarFeedingSource(PetalSource):
    """透過餵食精華產生的花瓣"""

    def __init__(self, nectar_amount: float, strategy: FeedingStrategy) -> None:
        self._nectar_amount = max(0.0, nectar_amount)
        self._strategy = strategy

    def calculate_petals(self) -> float:
        return self._strategy.convert_nectar_to_petals(self._nectar_amount)


class PikminReleaseSource(PetalSource):
    """透過丟棄皮克敏產生的花瓣（每隻固定 10 片）"""

    PETALS_PER_PIKMIN: int = 10

    def __init__(self, pikmin_count: int) -> None:
        self._pikmin_count = max(0, pikmin_count)

    def calculate_petals(self) -> float:
        return float(self._pikmin_count * self.PETALS_PER_PIKMIN)


# ==========================================
# 4. Domain Service (核心種花計算服務)
# ==========================================

class PlantingCalculator:
    """負責純粹的數學運算，與 UI 框架完全解耦"""

    SECONDS_PER_PETAL: int = 10

    def __init__(self, feeding_strategy: FeedingStrategy) -> None:
        self._strategy = feeding_strategy

    def calculate(self, data: CalculationInput) -> CalculationRecord:
        flower_display = data.custom_flower_name.strip() or "普通"
        fruits = FruitCatalog.get_fruits(data.color)

        expected_fruit_nectar = sum(
            fruit.avg_nectar * data.fruit_counts.get(fruit.name, 0)
            for fruit in fruits
        )

        # 需消耗精華 = max(0, 現有精華 + 預計探險水果精華 - 目標精華)
        raw_nectar_to_feed = data.current_nectar + expected_fruit_nectar - data.target_nectar
        nectar_to_feed = max(0.0, raw_nectar_to_feed)
        pikmin_to_release = max(0, data.pikmin_to_release)

        # 透過 PetalSource 統一計算各管道的新增花瓣
        nectar_source = NectarFeedingSource(nectar_to_feed, self._strategy)
        release_source = PikminReleaseSource(pikmin_to_release)
        petal_sources: Sequence[PetalSource] = (nectar_source, release_source)

        petals_from_nectar = nectar_source.calculate_petals()
        petals_from_release = int(release_source.calculate_petals())
        total_petals_gained = sum(source.calculate_petals() for source in petal_sources)

        if total_petals_gained <= 0:
            return CalculationRecord(
                color=data.color,
                flower_name=flower_display,
                strategy_name=self._strategy.name,
                current_petals=data.current_petals,
                max_petals=data.max_petals,
                current_nectar=data.current_nectar,
                target_nectar=data.target_nectar,
                pikmin_to_release=pikmin_to_release,
                expected_fruit_nectar=expected_fruit_nectar,
                nectar_to_feed=0.0,
                petals_from_nectar=0.0,
                petals_from_release=0,
                petals_gained=0.0,
                target_stop_petals=data.current_petals,
                petals_to_plant=0,
                planting_seconds=0,
                status="NO_NEED",
                note="現有精華加上探險水果未超過目標精華，且無需丟棄皮克敏，不需額外種花消耗花瓣。",
            )

        raw_target_stop = data.max_petals - total_petals_gained
        action_summary = self._build_action_summary(nectar_to_feed, pikmin_to_release)
        batch_hint = (
            "（提示：需餵食的精華大於目前持有量，請搭配探險水果邊收邊餵。）"
            if nectar_to_feed > data.current_nectar
            else ""
        )

        if raw_target_stop < 0:
            target_stop_petals = 0
            petals_to_plant = math.ceil(data.current_petals - raw_target_stop)
            status = "MULTI_ROUND"
            note = (
                f"預計新增的花瓣（共 {total_petals_gained:g} 片）已超過花瓣上限，需分批種花並{action_summary}，"
                f"累計總共需種掉 {petals_to_plant} 片花瓣。{batch_hint}"
            )
        elif data.current_petals <= math.floor(raw_target_stop):
            target_stop_petals = data.current_petals
            petals_to_plant = 0
            status = "ENOUGH_SPACE"
            note = (
                f"目前花瓣空位已足夠容納預計新增的 {total_petals_gained:g} 片花瓣，"
                f"不需先種花即可直接{action_summary}。{batch_hint}"
            )
        else:
            target_stop_petals = math.floor(raw_target_stop)
            petals_to_plant = data.current_petals - target_stop_petals
            status = "NORMAL"
            note = (
                f"請將花瓣種到剩餘 {target_stop_petals} 片（共消耗 {petals_to_plant} 片），"
                f"再{action_summary}即可補滿花瓣並達成目標。{batch_hint}"
            )

        return CalculationRecord(
            color=data.color,
            flower_name=flower_display,
            strategy_name=self._strategy.name,
            current_petals=data.current_petals,
            max_petals=data.max_petals,
            current_nectar=data.current_nectar,
            target_nectar=data.target_nectar,
            pikmin_to_release=pikmin_to_release,
            expected_fruit_nectar=expected_fruit_nectar,
            nectar_to_feed=nectar_to_feed,
            petals_from_nectar=petals_from_nectar,
            petals_from_release=petals_from_release,
            petals_gained=total_petals_gained,
            target_stop_petals=target_stop_petals,
            petals_to_plant=petals_to_plant,
            planting_seconds=petals_to_plant * self.SECONDS_PER_PETAL,
            status=status,
            note=note,
        )

    @staticmethod
    def _build_action_summary(nectar_to_feed: float, pikmin_to_release: int) -> str:
        actions: List[str] = []
        if nectar_to_feed > 0:
            actions.append(f"餵食約 {nectar_to_feed:g} 精華")
        if pikmin_to_release > 0:
            actions.append(f"丟棄 {pikmin_to_release} 隻皮克敏")
        return "並".join(actions)

    @staticmethod
    def format_duration(total_seconds: int) -> str:
        if total_seconds <= 0:
            return "0 秒"
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        parts: List[str] = []
        if hours > 0:
            parts.append(f"{hours} 小時")
        if minutes > 0:
            parts.append(f"{minutes} 分")
        if seconds > 0 or not parts:
            parts.append(f"{seconds} 秒")
        return " ".join(parts)


# ==========================================
# 5. Repository Pattern (Session 紀錄管理)
# ==========================================

class SessionRecordRepository:
    """封裝 Streamlit session_state，重新整理頁面時自動歸零"""

    _STATE_KEY = "pikmin_calculation_records"

    def __init__(self) -> None:
        if self._STATE_KEY not in st.session_state:
            st.session_state[self._STATE_KEY] = []

    def add(self, record: CalculationRecord) -> None:
        st.session_state[self._STATE_KEY].insert(0, record)

    def get_all(self) -> List[CalculationRecord]:
        return list(st.session_state[self._STATE_KEY])

    def delete_by_id(self, record_id: str) -> None:
        st.session_state[self._STATE_KEY] = [
            r for r in st.session_state[self._STATE_KEY] if r.record_id != record_id
        ]

    def clear_all(self) -> None:
        st.session_state[self._STATE_KEY] = []


class UsageGuideView:
    """獨立封裝操作說明文案與折疊介面，避免汙染主畫面流程控制"""

    @staticmethod
    def render() -> None:
        with st.expander("📖 第一次用嗎？30 秒看懂怎麼算", expanded=False):
            st.markdown(
                """
**這個工具幫你解決什麼？**  
探險帶回一堆水果、或想丟棄多餘皮克敏時，怕「精華領到爆倉浪費」或「花瓣滿出來浪費」？  
它會幫你算出：**現在該先把花瓣種到剩多少**，才能剛剛好把多餘的精華與花瓣全部裝滿不浪費。

**操作只要 3 步驟：**
1. **選花色與狀態**：選擇花色、填寫花種名稱（留空會顯示「普通」），並選擇餵食倍率（通常餵花苞是 **2 倍**）。
2. **填現有資源**：輸入目前花瓣、花瓣上限、目前精華、想保留的目標精華，再填入「預計丟棄的皮克敏數」與「探險待領水果」。
3. **按下計算照著種**：看上方顯示的 **「花瓣種到剩餘」** 與 **「預估種花時間」**，先種花空出位置，種完再去領水果、餵精華或丟皮克敏即可。

**舉個 10 秒看懂的小例子：**  
假設你的白色花瓣上限 `1200`（目前全滿）、白色精華 `1000`（目標保留 `1000`），探險待領 1 顆哈密瓜（均值 `98` 精華）：
* 這顆哈密瓜會讓你多出 `98` 精華，餵給花苞皮克敏會變成 `196` 片花瓣。
* 計算器會告訴你：**先把花瓣種到剩 `1004` 片（約 32 分 40 秒）**。
* 種完後再餵食精華，花瓣剛好補滿 `1200`，精華也剛好回到 `1000`！

**小提醒：**
* 水果給予的精華為浮動區間，本工具一律以「均值」估算，實務上可稍微多留一點空間。
* 每次計算都會記錄在頁面最下方，**重新整理網頁後所有紀錄會自動清空**。
                """
            )



# ==========================================
# 6. Presentation Layer (Streamlit 介面層)
# ==========================================

class PikminCalculatorApp:
    """負責組裝 UI 元件與協調業務服務"""

    def __init__(self) -> None:
        self._repo = SessionRecordRepository()
        self._strategies: Dict[str, FeedingStrategy] = {
            "葉子 / 花朵狀態 (1 精華 = 1 花瓣)": NormalFeedingStrategy(),
            "花苞狀態 (1 精華 = 2 花瓣)": BudFeedingStrategy(),
        }

    def run(self) -> None:
        st.set_page_config(
            page_title="Pikmin Bloom 種花計算器",
            page_icon="🌱",
            layout="centered",
        )
        st.title("🌱 Pikmin Bloom 種花計算器")
        st.caption("依據現有資源、探險水果均值與丟棄皮克敏數量，計算最佳種花目標與耗時（重新整理即清空紀錄）。")
        UsageGuideView.render()

        calc_input, selected_strategy = self._render_input_section()

        if st.button("計算並加入紀錄", type="primary", use_container_width=True):
            calculator = PlantingCalculator(selected_strategy)
            record = calculator.calculate(calc_input)
            self._repo.add(record)
            self._render_latest_result(record)

        st.divider()
        self._render_history_section()

    def _render_input_section(self) -> Tuple[CalculationInput, FeedingStrategy]:
        col1, col2 = st.columns(2)
        with col1:
            selected_color = st.selectbox(
                "選擇花的顏色",
                options=list(FlowerColor),
                format_func=lambda c: c.value,
            )
        with col2:
            custom_flower_name = st.text_input(
                "輸入花種名稱（留空顯示「普通」）",
                placeholder="例如：洋桔梗、鼠尾草...",
            )

        strategy_label = st.radio(
            "皮克敏餵食狀態",
            options=list(self._strategies.keys()),
            horizontal=True,
        )
        selected_strategy = self._strategies[strategy_label]

        st.subheader("📦 目前資源與目標設定")
        r1_c1, r1_c2 = st.columns(2)
        with r1_c1:
            current_petals = st.number_input("目前花瓣數量", min_value=0, value=1200, step=10)
            current_nectar = st.number_input("目前精華數量", min_value=0, value=1000, step=10)
        with r1_c2:
            max_petals = st.number_input("花瓣上限", min_value=1, value=1200, step=50)
            target_nectar = st.number_input("目標精華數量", min_value=0, value=1000, step=50)

        pikmin_to_release = st.number_input(
            f"預計丟棄的皮克敏數量（1 隻 = {PikminReleaseSource.PETALS_PER_PIKMIN} 花瓣，預設 0）",
            min_value=0,
            value=0,
            step=1,
        )

        st.subheader(f"🍉 探險水果數量（{selected_color.value}精華）")
        fruits = FruitCatalog.get_fruits(selected_color)
        fruit_counts: Dict[str, int] = {}

        cols = st.columns(2)
        for idx, fruit in enumerate(fruits):
            with cols[idx % 2]:
                fruit_counts[fruit.name] = st.number_input(
                    fruit.display_label,
                    min_value=0,
                    value=0,
                    step=1,
                    key=f"fruit_{selected_color.name}_{fruit.name}",
                )

        calc_input = CalculationInput(
            color=selected_color,
            custom_flower_name=custom_flower_name,
            current_petals=int(current_petals or 0),
            max_petals=int(max_petals or 1),
            current_nectar=int(current_nectar or 0),
            target_nectar=int(target_nectar or 0),
            fruit_counts=fruit_counts,
            pikmin_to_release=int(pikmin_to_release or 0),
        )
        return calc_input, selected_strategy

    def _render_latest_result(self, record: CalculationRecord) -> None:
        st.subheader(f"📊 本次計算結果：{record.color.value}【{record.flower_name}】")

        m1, m2, m3 = st.columns(3)
        stop_label = "需分批種空" if record.status == "MULTI_ROUND" else f"{record.target_stop_petals} 片"
        m1.metric("花瓣種到剩餘", stop_label)
        m2.metric("共需消耗花瓣", f"{record.petals_to_plant} 片")
        m3.metric("預估種花時間", PlantingCalculator.format_duration(record.planting_seconds))

        if record.status == "MULTI_ROUND":
            st.warning(record.note)
        elif record.status in ("NO_NEED", "ENOUGH_SPACE"):
            st.info(record.note)
        else:
            st.success(record.note)

        st.caption(
            f"明細：探險水果預期精華 `{record.expected_fruit_nectar:g}` ｜ "
            f"需餵食精華 `{record.nectar_to_feed:g}`（`+{record.petals_from_nectar:g}` 花瓣） ｜ "
            f"丟棄皮克敏 `{record.pikmin_to_release}` 隻（`+{record.petals_from_release}` 花瓣） ｜ "
            f"總計新增花瓣 `{record.petals_gained:g}`"
        )

    def _render_history_section(self) -> None:
        records = self._repo.get_all()
        header_col, btn_col = st.columns([4, 1])
        with header_col:
            st.subheader(f"📝 本次計算紀錄（共 {len(records)} 筆）")
        with btn_col:
            if records:
                st.button("全部清空", on_click=self._repo.clear_all, use_container_width=True)

        if not records:
            st.caption("目前尚無計算紀錄。")
            return

        for record in records:
            with st.container(border=True):
                top_left, top_right = st.columns([5, 1])
                with top_left:
                    st.markdown(
                        f"**{record.color.value}｜{record.flower_name}** "
                        f"`{record.created_at}` · *{record.strategy_name}*"
                    )
                with top_right:
                    st.button(
                        "刪除",
                        key=f"del_{record.record_id}",
                        on_click=self._repo.delete_by_id,
                        args=(record.record_id,),
                        use_container_width=True,
                    )

                duration_text = PlantingCalculator.format_duration(record.planting_seconds)
                stop_text = "分批種空" if record.status == "MULTI_ROUND" else f"剩 {record.target_stop_petals} 片"
                st.write(
                    f"🎯 目標：**{stop_text}**（需種 **{record.petals_to_plant}** 片）｜ "
                    f"⏱️ 耗時：**{duration_text}**"
                )
                st.caption(
                    f"花瓣 {record.current_petals}/{record.max_petals} ｜ "
                    f"精華 {record.current_nectar} → 目標 {record.target_nectar} ｜ "
                    f"水果均值 +{record.expected_fruit_nectar:g} ｜ "
                    f"需餵食 {record.nectar_to_feed:g} ｜ "
                    f"丟棄 {record.pikmin_to_release} 隻 (+{record.petals_from_release} 花瓣)"
                )


if __name__ == "__main__":
    app = PikminCalculatorApp()
    app.run()