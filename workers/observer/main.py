from __future__ import annotations

import json


def main() -> None:
    print(
        json.dumps(
            {
                "worker": "observer",
                "status": "disabled",
                "reason": "not enabled in S0",
                "persistence_mode": "memory",
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
