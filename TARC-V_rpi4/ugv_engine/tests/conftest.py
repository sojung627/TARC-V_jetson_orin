"""pytest 공통 — 프로젝트 루트를 임포트 경로에 올린다 (어느 CWD에서 돌려도 성립)."""
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)
