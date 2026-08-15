"""리눅스 단일 실행파일(run) 빌드 로직 — make_executable.sh가 이것만 호출한다.

kiosk feat/hand_bend build_exe_helper.py 이식 (기획서 5.1·5.2):
PyInstaller는 시스템 파이썬에 깔지 않는다 — 빌드 전용 임시 venv에만 설치하고
끝나면 지운다. 결과물(run)만 프로젝트 루트에 남는다.

⚠rclpy 리스크 (기획서 5.3): PyInstaller가 rclpy(C 확장·동적 로딩)를 묶을 때
hidden-import 누락이 잦다 — --collect-all 로 통째로 담고, 그래도 실패하면
폴백은 시스템 파이썬 직실행(run_linux.sh) + systemd 등록이다.
"""
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUILD_VENV_DIR = os.path.join(ROOT_DIR, ".build_venv_tmp")

# rclpy 계열은 동적 로딩이라 자동 수집이 안 된다 — 통째로 담는다 (기획서 5.3)
COLLECT_ALL_PACKAGES = ("rclpy", "rpyutils", "rosidl_parser")


def _create_build_venv():
    print("[INFO] 빌드용 임시 venv 생성 (시스템 site-packages 접근 허용 — ROS 참조)...")
    subprocess.run([sys.executable, "-m", "venv", "--system-site-packages",
                    BUILD_VENV_DIR], cwd=ROOT_DIR, check=True)
    return os.path.join(BUILD_VENV_DIR, "bin", "python")


def _build_exe(build_python):
    print("[INFO] PyInstaller 설치(빌드 전용 venv)...")
    subprocess.run([build_python, "-m", "pip", "install", "--quiet", "pyinstaller"],
                   cwd=ROOT_DIR, check=True)

    print("[INFO] run 빌드 중 (rclpy 번들 포함 — 수 분 걸린다. RPi4는 스왑 확보 권장)...")
    cmd = [
        build_python, "-m", "PyInstaller", "--onefile", "--console", "--name", "run",
        "--distpath", ROOT_DIR,
        "--workpath", os.path.join(BUILD_VENV_DIR, "work"),
        "--specpath", BUILD_VENV_DIR,
    ]
    for package in COLLECT_ALL_PACKAGES:
        cmd += ["--collect-all", package]
    cmd.append(os.path.join(ROOT_DIR, "main.py"))
    subprocess.run(cmd, cwd=ROOT_DIR, check=True)


def main():
    build_python = _create_build_venv()
    try:
        _build_exe(build_python)
    except subprocess.CalledProcessError as exc:
        print(f"[FAIL] 빌드 실패 — {exc}")
        print("[FAIL] 폴백: scripts/run_linux.sh(직실행) + systemd 등록 (기획서 5.3)")
        return 1
    finally:
        print("[INFO] 임시 venv 정리...")
        shutil.rmtree(BUILD_VENV_DIR, ignore_errors=True)

    print("[DONE] run 생성 완료 — 실행: source /opt/ros/humble/setup.bash && ./run")
    print("[NEXT] 실기에서 ./run 기동·SLAM 연결까지 반드시 확인할 것 (기획서 5.3 —")
    print("       rclpy hidden-import 누락은 빌드 성공 후 실행 시점에 터진다)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
