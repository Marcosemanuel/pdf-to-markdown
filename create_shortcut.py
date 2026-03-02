import os
import sys
from pathlib import Path
from PIL import Image

def create_ico():
    try:
        current_dir = Path(__file__).parent
        png_path = current_dir / "icon.png"
        ico_path = current_dir / "icon.ico"
        
        if png_path.exists():
            print(f"Converting {png_path} to ICO...")
            img = Image.open(png_path)
            img.save(ico_path, format='ICO', sizes=[(256, 256)])
            print(f"Created icon.ico at {ico_path}")
            return str(ico_path)
        else:
            print(f"Icon file not found at {png_path}")
    except Exception as e:
        print(f"Error creating ICO: {e}")
    return None

def create_desktop_shortcut(target_script, icon_path):
    desktop_dir = Path(os.path.expanduser("~/Desktop"))
    shortcut_path = desktop_dir / "PDF to Markdown.lnk"
    
    # Use pythonw.exe to run without console
    python_exe = sys.executable.replace("python.exe", "pythonw.exe")
    script_path = str(Path(target_script).absolute())
    working_dir = str(Path(target_script).parent.absolute())
    
    print(f"Creating shortcut at {shortcut_path}")
    print(f"Target: {python_exe} {script_path}")
    print(f"Icon: {icon_path}")
    
    vbs_content = f"""
    Set oWS = WScript.CreateObject("WScript.Shell")
    sLinkFile = "{shortcut_path}"
    Set oLink = oWS.CreateShortcut(sLinkFile)
    oLink.TargetPath = "{python_exe}"
    oLink.Arguments = \"\"\"{script_path}\"\"\"
    oLink.WorkingDirectory = "{working_dir}"
    oLink.Description = "PDF to Markdown Converter"
    oLink.IconLocation = "{icon_path}"
    oLink.Save
    """
    
    vbs_file = Path("create_shortcut.vbs")
    try:
        vbs_file.write_text(vbs_content)
        os.system(f"cscript //Nologo {vbs_file}")
        print(f"Shortcut created successfully!")
    finally:
        if vbs_file.exists():
            vbs_file.unlink()

if __name__ == "__main__":
    ico_path = create_ico()
    if ico_path:
        create_desktop_shortcut("pdf_to_md_gui.py", ico_path)
    else:
        print("Creating shortcut without custom icon")
        create_desktop_shortcut("pdf_to_md_gui.py", sys.executable)
