from pathlib import Path
from enum import Enum

class ThresholdMethod(Enum):
    invlaid = 0
    otsu = 1
    hu = 2

    def from_string(name: str):
        if name == "otsu":
            return ThresholdMethod.otsu
        if name == "hu":
            return ThresholdMethod.hu

        return ThresholdMethod.invlaid


class RemoverSettings:
    input_folder : Path
    output_folder : Path
    dicom_re: str
    threshold_method : ThresholdMethod = ThresholdMethod.invlaid

    # nur bei ThresholdMethod = hu
    min_hu_value : int = -1000
    max_hu_value : int = 3000

    # nur bei otsu
    threshold_plausability_check : bool = True

    component_plausability_check : bool = True
    # nur wenn component_plausability_check True
    plausability_overlap : float = 0.10

    additional_component_selection : bool = True
    # nur wenn additional_component_selection True
    additional_component_overlap : float = 0.80

    dilation : tuple[int, int] = (3, 3)


    @staticmethod
    def from_args(args):
        settings = RemoverSettings()
        settings.input_folder = args["input_folder"]
        settings.output_folder = args["output_folder"]
        settings.dicom_re = args["dicom_re"]
        settings.threshold_method = ThresholdMethod.from_string(args["threshold_method"])
        if settings.threshold_method == ThresholdMethod.invlaid:
            raise ValueError("No valid threshold method supplied")
        settings.min_hu_value = args["min_hu_value"]
        settings.max_hu_value = args["max_hu_value"]
        settings.threshold_plausability_check = args["threshold_plausability_check"]
        settings.component_plausability_check = args["component_plausability_check"]
        settings.plausability_overlap = args["plausability_overlap"]
        settings.additional_component_selection = args["additional_component_selection"]
        settings.additional_component_overlap = args["additional_component_overlap"]
        settings.dilation = tuple(args["dilation"])
        settings.display = args["display"]
        settings.additional_component_min_hu = args["additional_component_min_hu"]
        settings.additional_component_max_hu = args["additional_component_max_hu"]
        settings.backwards_pass = args["backwards_pass"]

        return settings


