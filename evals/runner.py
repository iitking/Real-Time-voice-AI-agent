"""CLI Eval Runner: Executes scenarios and computes overall scorecards.
"""

import asyncio
import json
import os
import glob
from tabulate import tabulate
from src.server.session import CallSession
from evals.simulated_caller import SimulatedCaller
from src.utils.logger import logger


async def run_all_evals():
    scenarios_dir = os.path.join(os.path.dirname(__file__), "scenarios")
    scenario_files = glob.glob(os.path.join(scenarios_dir, "*.json"))

    print("\n" + "=" * 70)
    print("🚀 EXECUTING AUTOMATED VOICE AGENT EVALUATION SUITE")
    print("=" * 70)

    scorecard = []
    total_scenarios = len(scenario_files)
    passed_scenarios = 0

    for file_path in scenario_files:
        with open(file_path, "r", encoding="utf-8") as f:
            scenario_data = json.load(f)

        session = CallSession()
        await session.start()

        caller = SimulatedCaller(session)
        result = await caller.run_scenario(scenario_data)

        await session.close()

        status = "PASSED ✅" if result["success"] else "FAILED ❌"
        if result["success"]:
            passed_scenarios += 1

        avg_latency = sum(t["elapsed_ms"] for t in result["turn_results"]) / max(1, len(result["turn_results"]))
        scorecard.append([
            result["scenario"],
            status,
            len(result["turn_results"]),
            f"{avg_latency:.1f} ms",
            result["interruption_count"]
        ])

    print("\n" + tabulate(
        scorecard,
        headers=["Scenario Name", "Outcome", "Turns", "Avg Turn Latency", "Interruptions Handled"],
        tablefmt="fancy_grid"
    ))

    success_rate = (passed_scenarios / total_scenarios) * 100 if total_scenarios > 0 else 0
    print(f"\n🎯 Overall Task Success Rate: {success_rate:.1f}% ({passed_scenarios}/{total_scenarios})")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(run_all_evals())

# Scenario runner parallel
