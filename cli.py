import argparse
from tqdm import tqdm
from pathlib import Path

from settings import RemoverSettings
from removenoise import NoiseRemover


def build_parser():
    parser = argparse.ArgumentParser(
        description="Remove noise from DICOM images in an input folder."
    )
    parser.add_argument(
        "--input_folder", 
        type=Path, 
        help="Root input directory searched recursively for folders containing files matching --dicom-re.",
        required=True)
    parser.add_argument(
        "--output_folder", 
        type=Path, 
        help="Root output directory for the processed DICOM folders.",
        required=True)
    parser.add_argument(
        "--dicom-re",
        default="*.dcm",
        help='Glob pattern used inside the input folder to find DICOM folders and files (default: "*.dcm").',
    )
    parser.add_argument(
        "--threshold-method",
        choices=("otsu", "hu"),
        default="otsu",
        help="Segmentation thresholding method (default: otsu).",
    )
    parser.add_argument(
        "--min-hu-value",
        type=int,
        default=-1024,
        help=(
            "Inclusive lower HU bound for HU thresholding (default: -1024)."
            "Used only if the selected --threshold-method option is hu."
        ),
    )
    parser.add_argument(
        "--max-hu-value",
        type=int,
        default=3000,
        help=(
            "Inclusive upper HU bound for HU thresholding (default: 3000)."
            "Used only if the selected --threshold-method option is hu."
        ),
    )
    parser.add_argument(
        "--threshold-plausability-check",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Enable or disable Otsu threshold plausibility checks (default: enabled)."
            "Used only if the selected --threshold-method option is otsu."
        ),
    )
    parser.add_argument(
        "--component-plausability-check",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable or disable largest-component overlap checks (default: enabled).",
    )
    parser.add_argument(
        "--plausability-overlap",
        type=float,
        default=0.10,
        help="Minimum overlap ratio for component plausibility (default: 0.10).",
    )
    parser.add_argument(
        "--additional-component-selection",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Enable or disable selection of additional components (default: enabled).",
    )
    parser.add_argument(
        "--additional-component-overlap",
        type=float,
        default=0.80,
        help="Minimum overlap ratio for adding another component (default: 0.80).",
    )
    parser.add_argument(
        "--dilation",
        nargs=2,
        type=int,
        metavar=("ROWS", "COLUMNS"),
        default=(3, 3),
        help="Dilation footprint dimensions (default: (3, 3)).",
    )
    parser.add_argument(
        "--display",
        action=argparse.BooleanOptionalAction,
        default=False,
        help=(
            "Save a PNG visualization of each slice (input image, segmentation mask, "
            "and processed image) in the output folder's 'graphics' subfolder "
            "(default: disabled)."
        ),
    )
    parser.add_argument(
        "--additional-component-min-hu",
        type=int,
        default=-1024,
        help=(
            "Inclusive lower HU bound for overlap counting when selecting additional "
            "components; does not affect the primary segmentation threshold "
            "(default: -1024)."
        ),
    )
    parser.add_argument(
        "--additional-component-max-hu",
        type=int,
        default=3000,
        help=(
            "Inclusive upper HU bound for overlap counting when selecting additional "
            "components; does not affect the primary segmentation threshold "
            "(default: 3000)."
        ),
    )
    parser.add_argument(
        "--backwards-pass",
        action=argparse.BooleanOptionalAction,
        default=True,
        help=(
            "Enable two-pass inter-slice mask refinement: process slices in order, "
            "then refine masks in reverse using the next slice's mask. "
            "All slice data is kept in memory (default: enabled)."
            "Use --no-backwards-pass to disable."
        ),
    )
    return parser

def find_dicom_folders(root_folder: Path, dicom_re: str) -> list[Path]:
    """Return each folder containing at least one matching DICOM file."""
    return sorted(
        {
            file_path.parent
            for file_path in root_folder.rglob(dicom_re)
            if file_path.is_file()
        },
        key=lambda folder: str(folder),
    )

def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.input_folder.is_dir():
        parser.error(f"input_folder must be an existing directory: {args.input_folder}")

    # Discover matching files recursively, then process each containing folder once.
    dicom_folders = find_dicom_folders(args.input_folder, args.dicom_re)

    if not dicom_folders:
        parser.error(
            f"No folders containing files matching {args.dicom_re} "
            f"were found under {args.input_folder}"
        )

    if args.min_hu_value >= args.max_hu_value:
        parser.error("--min-hu-value must be less than --max-hu-value")
    if not 0 <= args.plausability_overlap <= 1:
        parser.error("--plausability-overlap must be between 0 and 1")
    if not 0 <= args.additional_component_overlap <= 1:
        parser.error("--additional-component-overlap must be between 0 and 1")
    if any(size <= 0 for size in args.dilation):
        parser.error("--dilation dimensions must be positive integers")
    if args.additional_component_min_hu >= args.additional_component_max_hu:
        parser.error("--additional_component_min_hu must be less than --additional_component_max_hu")

    print("------------------------------- Starting DICOM noise removal ----------------------------")
    print(f"  Input folder:  {args.input_folder}")
    print(f"  Output folder: {args.output_folder}")
    print(f"  File pattern:  {args.dicom_re}")
    print(f"  Folders found: {len(dicom_folders)}")


    for dicom_folder in tqdm(dicom_folders, desc="Processing DICOM folders", unit="folder"):
        output_folder = args.output_folder / f"{dicom_folder.name}_cleaned"

        output_folder.mkdir(parents=True, exist_ok=True)

        settings_args = vars(args).copy()
        settings_args["input_folder"] = dicom_folder
        settings_args["output_folder"] = output_folder

        settings = RemoverSettings.from_args(settings_args)
        NoiseRemover(settings).remove_noise()

    print()
    print(f"Finished processing {len(dicom_folders)} DICOM folders.")
    print(f"Cleaned files are in: {args.output_folder}")


if __name__ == "__main__":
    main()
