import json
import sys
from playwright.sync_api import Error as BrowserError
from worker import dispatch


def main():
    try:
        tool, args = json.load(sys.stdin)
        return {"data": dispatch(tool, args)}
    except BrowserError as exc:
        import traceback

        stack = [
            v
            for v in traceback.extract_tb(exc.__traceback__)
            if v.filename.endswith(
                (
                    "model.py",
                    "worker.py",
                    "scope.py",
                    "session.py",
                    "local_cad.py",
                    "motion.py",
                )
            )
        ]
        where = (
            stack[-1].name + " line " + str(stack[-1].lineno) if stack else "browser"
        )
        return {
            "failure": f"UI failed at {where}. Check the saved result before retrying."
        }
    except (ValueError, RuntimeError) as exc:
        return {"failure": str(exc)[:480]}
    except Exception as exc:
        return {"failure": type(exc).__name__ + " in worker. Check the live result."}


if __name__ == "__main__":
    print(json.dumps(main(), allow_nan=False))
