from pathlib import Path
import platform
import os


def get_config_root_dir():
    """
    Return OS-specific configuration directory
    This has only been tested on Windows
    """
    system = platform.system()
    home = Path.home()
    app_name = "Chromatify"

    if system == "Windows":
        local_app_data = os.environ.get(
            "LOCALAPPDATA", home / "AppData" / "Local" 
        )
        return Path(local_app_data) / app_name / app_name
    elif system == "Darwin":  # macOS
        return home / "Library" / "Prefernces" / app_name / app_name
    else:  # Linux
        xdg_config = os.environ.get("XDG_CONFIG_HOME", home / ".config")
        return Path(xdg_config) / app_name / app_name

def format_path(path):
    # replace backslashes with forward slashes on Windows
    if platform.system() == "Windows":
        return path.replace("\\", "/")
    else:
        return path

def main():
    # Define the directory and file paths
    target_dir = get_config_root_dir()
    ini_file_path = target_dir / "settings.ini"

    # Ensure the directories exist
    target_dir.mkdir(parents=True, exist_ok=True)

    print(f"Creating configuration file at: {ini_file_path}\n")
    print("Please provide values for the following settings (press Enter to leave blank):")

    # Prompt the user for each setting value
    sam2_path = input("Enter SAM2 checkpoint filename: ").strip()
    ddcolor_path = input("Enter DDColor shared directory path: ").strip()
    deoldify_path = input("Enter DeOldify shared directory path: ").strip()

    # Write the configuration to the .ini file
    with open(ini_file_path, "w", encoding="utf-8") as configfile:
        configfile.write("[General]\n")
        configfile.write(f"segmentation_checkpoint_path={format_path(sam2_path)}\n")
        configfile.write(f"ddcolor_shared_file_path={format_path(ddcolor_path)}\n")
        configfile.write(f"deoldify_shared_file_path={format_path(deoldify_path)}\n")

    print(f"\nCreated 'settings.ini' in {target_dir}")


if __name__ == "__main__":
    main()
