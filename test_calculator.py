import unittest

from app import (
    BudFeedingStrategy,
    CalculationInput,
    FlowerColor,
    PlantingCalculator,
)


class TestPlantingCalculator(unittest.TestCase):
    def setUp(self) -> None:
        self.calculator = PlantingCalculator(BudFeedingStrategy())

    def test_normal_case_with_default_flower_name(self) -> None:
        """白花、留空花種、1 顆哈密瓜(均值 98) 餵花苞(2倍) 應產生 196 花瓣"""
        calc_input = CalculationInput(
            color=FlowerColor.WHITE,
            custom_flower_name="   ",
            current_petals=1200,
            max_petals=1200,
            current_nectar=1000,
            target_nectar=1000,
            fruit_counts={"哈密瓜 (Melon)": 1},
            pikmin_to_release=0,
        )
        record = self.calculator.calculate(calc_input)
        self.assertEqual(record.flower_name, "普通")
        self.assertEqual(record.target_stop_petals, 1004)
        self.assertEqual(record.petals_to_plant, 196)
        self.assertEqual(record.planting_seconds, 1960)
        self.assertEqual(record.status, "NORMAL")

    def test_pikmin_release_only_when_nectar_below_target(self) -> None:
        """精華未達目標，但丟棄 5 隻皮克敏仍應騰出 50 片花瓣空間"""
        calc_input = CalculationInput(
            color=FlowerColor.BLUE,
            custom_flower_name="洋桔梗",
            current_petals=1200,
            max_petals=1200,
            current_nectar=500,
            target_nectar=1000,
            fruit_counts={},
            pikmin_to_release=5,
        )
        record = self.calculator.calculate(calc_input)
        self.assertEqual(record.nectar_to_feed, 0.0)
        self.assertEqual(record.petals_from_release, 50)
        self.assertEqual(record.target_stop_petals, 1150)
        self.assertEqual(record.petals_to_plant, 50)
        self.assertEqual(record.status, "NORMAL")

    def test_multi_round_overflow(self) -> None:
        """預計新增花瓣大於花瓣上限時，應標記為 MULTI_ROUND 並計算跨輪總片數"""
        calc_input = CalculationInput(
            color=FlowerColor.WHITE,
            custom_flower_name="",
            current_petals=1200,
            max_petals=1200,
            current_nectar=1000,
            target_nectar=1000,
            fruit_counts={"哈密瓜 (Melon)": 7},  # 98 * 7 = 686 精華 -> 1372 花瓣
            pikmin_to_release=0,
        )
        record = self.calculator.calculate(calc_input)
        self.assertEqual(record.status, "MULTI_ROUND")
        self.assertEqual(record.target_stop_petals, 0)
        self.assertEqual(record.petals_to_plant, 1372)

    def test_enough_space_no_planting_needed(self) -> None:
        """目前花瓣空位已夠裝時，不需種花"""
        calc_input = CalculationInput(
            color=FlowerColor.WHITE,
            custom_flower_name="",
            current_petals=900,
            max_petals=1200,
            current_nectar=1000,
            target_nectar=1000,
            fruit_counts={"哈密瓜 (Melon)": 1},
            pikmin_to_release=0,
        )
        record = self.calculator.calculate(calc_input)
        self.assertEqual(record.status, "ENOUGH_SPACE")
        self.assertEqual(record.petals_to_plant, 0)


if __name__ == "__main__":
    unittest.main()
