import subprocess
import sys
import os
import shutil
import time

def run_cmd(cmd):
    print(f"Running command: {cmd}")
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if result.returncode != 0:
        print("ERROR during build:")
        print(result.stderr)
        sys.exit(result.returncode)
    else:
        print("SUCCESS!")
        print(result.stdout[:500] + "... (truncated)" if len(result.stdout) > 500 else result.stdout)

def build():
    # Clean old build directory
    for folder in ["build", "dist_out"]:
        if os.path.exists(folder):
            print(f"Removing old {folder} directory...")
            try:
                shutil.rmtree(folder)
            except Exception as e:
                print(f"Warning: could not delete {folder} - {e}")
                
    time.sleep(1)
            
    # 1. Compile Student Agent
    print("\n==============================================")
    print("Building Student Agent executable (Hidden Background)...")
    print("==============================================")
    run_cmd("pyinstaller --clean --onefile --noconsole --distpath dist_out --name=VisionDeskStudent main_student.py")
    
    # 2. Compile Teacher Console
    print("\n==============================================")
    print("Building Teacher Console executable (Branded UI)...")
    print("==============================================")
    run_cmd('pyinstaller --clean --onefile --noconsole --distpath dist_out --add-data "assets;assets" --name=VisionDeskTeacher main_teacher.py')
    
    # Copy output files to dist folder if possible
    os.makedirs("dist", exist_ok=True)
    for exe in ["VisionDeskStudent.exe", "VisionDeskTeacher.exe"]:
        src = os.path.join("dist_out", exe)
        dst = os.path.join("dist", exe)
        if os.path.exists(src):
            try:
                shutil.copy2(src, dst)
                print(f"Copied {exe} to dist/")
            except Exception as e:
                print(f"Note: Saved to dist_out/{exe} (dist/{exe} locked: {e})")

    print("\n==============================================")
    print("ALL BUILDS COMPLETED SUCCESSFULLY!")
    print("Output executables are located in: E:\\VisionDesk\\dist_out and E:\\VisionDesk\\dist")
    print("==============================================")

if __name__ == '__main__':
    build()
