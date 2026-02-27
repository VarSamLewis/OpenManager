#!/usr/bin/env python3
"""Fake agent that asks questions periodically."""

import time

print("Starting up...")
time.sleep(1)
print("Thinking...")
time.sleep(2)
print("I've analyzed your code.")
print("Should I apply the refactor? (y/n)")
response = input("> ")
print(f"Got: {response}")
print("Working on it...")
time.sleep(3)
print("Done! Any other changes?")
response = input("> ")
print(f"Got: {response}")
print("All done!")
