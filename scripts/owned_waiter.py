"""Disposable, idle child of the terminal approval lab. Never run commands."""
import select

if __name__ == "__main__":
    select.select([0], [], [], 30)
