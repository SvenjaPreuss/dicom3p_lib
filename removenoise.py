"""
CT preprocessing for automated removal of undesired structures.

The method incorporates configurable intensity thresholding,
inter-slice consistency assessment, overlap-based component
selection, and bidirectional mask refinement.

Author: Svenja Preuss

Development was initially based on the preprocessing pipeline
by Martin Lo:
https://github.com/MartinLLo/preprocessing_pipeline
"""

import pydicom
import numpy as np
from scipy import ndimage
import matplotlib.pyplot as plt
from skimage import morphology, filters
from pydicom.pixels import apply_rescale

from settings import RemoverSettings, ThresholdMethod

class NoiseRemover:
    _settings: RemoverSettings

    def __init__(self, settings: RemoverSettings):
        self._settings = settings


    def hu_thresholding(self, image, min_value, max_value):
        """Return a boolean mask for pixels within the inclusive HU range."""
        threshold_image = np.where((image >= min_value) & (image <= max_value), True, False)
        return threshold_image



    def mask_only(self, dicom_data: pydicom.FileDataset, index: int, last_threshold: float, last_mask):
        """Segment one CT slice and return the mask and supporting data."""
        image = dicom_data.pixel_array
        hu_image = apply_rescale(image, dicom_data)

        if self._settings.threshold_method == ThresholdMethod.hu:
            thresholded_image = self.hu_thresholding(hu_image, self._settings.min_hu_value, self._settings.max_hu_value)

        elif self._settings.threshold_method == ThresholdMethod.otsu:
            threshold_value = filters.threshold_otsu(hu_image)

            # Reject implausible Otsu thresholds and abrupt changes between adjacent slices.
            if self._settings.threshold_plausability_check:
                # Otsu can be biased by large padding or an incomplete field of view.
                if threshold_value < -1024 or threshold_value > 3072:
                    print(f"Warning: Threshold value {threshold_value} at index {index} is outside the valid range [-1024, 3072]. Computing new Threshold.")
                    valid_pixels = hu_image[(hu_image >= -1024) & (hu_image <= 3072)]
                    threshold_value = filters.threshold_otsu(valid_pixels)

                if last_threshold is None:
                    last_threshold = threshold_value

                # Large threshold jumps are unlikely for adjacent CT slices.
                threshold_diff = abs(threshold_value - last_threshold)
                if threshold_diff > 200:
                    print(f"Warning: Threshold value {threshold_value} at index {index} differs significantly from last threshold {last_threshold}. Using last threshold instead.")
                    threshold_value = last_threshold
                else:
                    last_threshold = threshold_value

            thresholded_image = hu_image > threshold_value
        
        else:
            print("Invalid thresholding method. Choose between hu and otsu.")

        # Label the foreground components and sort them by size, largest first.
        labels, _ = ndimage.label(thresholded_image)

        component_ids, component_sizes = np.unique(
            labels[labels > 0],
            return_counts=True
        )

        sorted_components = component_ids[
            np.argsort(-component_sizes, kind="stable")
        ]
  
        # Preserve an empty mask if no sufficiently overlapping component is found.
        mask = np.zeros_like(labels, dtype=bool)
        selected_component = 0

        # Select the largest component that remains consistent with the previous slice.
        for component in sorted_components:

            candidate_mask = labels == component

            if last_mask is not None and self._settings.component_plausability_check:

                _, overlap_percentage = self.get_overlap(
                    last_mask, candidate_mask
                )

                if overlap_percentage < self._settings.plausability_overlap:
                    continue

            mask = candidate_mask
            selected_component = component
            break

        if selected_component == 0:
            print(f"Warning: No valid component found at index {index}.")

        # The first slice has no previous mask to use for refinement.
        if last_mask is not None:
            mask_refined = self.refine_mask(
                mask, hu_image, labels, last_mask, selected_component
            )
        else:
            mask_refined = mask

        return mask_refined, hu_image, image, last_threshold, labels, selected_component

    def visualize_segmentation(self, image, mask, image_cleaned, index):
        """Save a side-by-side visualization of the input, mask, and result."""
        fig, axes = plt.subplots(1, 3, figsize=(12, 4))

        plots = {
            "Input Image": image,
            "Segmentation Mask": mask,
            "Processed Image": image_cleaned
        }

        for ax, (title, data) in zip(axes, plots.items()):
            ax.imshow(data, cmap="gray")
            ax.set_title(title)
            ax.set_axis_off()

        fig.tight_layout()

        graphics_output_folder = self._settings.output_folder / "graphics"
        graphics_output_folder.mkdir(parents=True, exist_ok=True)

        fig.savefig(graphics_output_folder / f"image_{index}.png")
        plt.close(fig)

    def mask_array(self, image, mask, index):
        """Replace all pixels outside the retained mask with the image minimum."""
        minval = np.min(image)

        image_cleaned = np.where(mask, image, minval)

        if self._settings.display:
            self.visualize_segmentation(image, mask, image_cleaned, index)
        
        return image_cleaned
            
    def is_dicom_image(self, file: str, image_orientation):
        """Validate a DICOM file and read orientation and position metadata."""
        dicom_data = None
        image_position = None
        try:
            dicom_data = pydicom.dcmread(file, force=True)

            if "TransferSyntaxUID" not in dicom_data.file_meta:
                print(f"Skipping {file}: missing TransferSyntaxUID.")
                return False, dicom_data, image_orientation, image_position

            # Validate image readability
            _ = dicom_data.pixel_array
            
            image_position = dicom_data[0x20, 0x32].value

            if image_orientation is None:
                image_orientation = dicom_data[0x20,0x37].value

            return True, dicom_data, image_orientation, image_position
            
        except (AttributeError, TypeError, KeyError) as error:
            print(f"Skipping {file}: not a valid, readable DICOM image ({error}).")

            return False, None, image_orientation, None

    def get_overlap(self, reference_mask, label_area):
        """Return the absolute and relative overlap of two binary masks."""
        overlap = np.logical_and(reference_mask, label_area)
        overlap_count = np.sum(overlap)
        percentage_overlap = overlap_count / np.sum(label_area) if np.sum(label_area) > 0 else 0

        return overlap_count, percentage_overlap

    def get_overlaps(self, labels, hu_image, reference_mask, selected_component):
        """Count pixels of neighboring components that overlap the reference mask."""
        overlap_count_labels = {}

        # Limit overlap counting to the configured HU range.
        hu_mask = np.where((hu_image >= self._settings.additional_component_min_hu) & (hu_image <= self._settings.additional_component_max_hu), True, False)
        overlap_mask = np.where((labels == 0) | (labels == selected_component), False, (reference_mask) & (hu_mask))

        bins = np.bincount(labels[overlap_mask].astype(int))

        for i in range(len(bins)):
            if bins[i] > 0:
                overlap_count_labels[i] = bins[i]

        return overlap_count_labels


    def refine_mask(self, mask_current, hu_image, labels, reference_mask, selected_component):
        """Add consistent disconnected components, fill holes, and dilate the mask."""
        if self._settings.additional_component_selection:
            overlap_count_labels = self.get_overlaps(labels, hu_image, reference_mask, selected_component)
            label_count = np.bincount(labels.ravel().astype(int))

            for label, counts in overlap_count_labels.items():
                if counts > 0:
                    overlap_percentage = counts / label_count[label]
                    if overlap_percentage > self._settings.additional_component_overlap:
                        mask_current[labels == label] = True
            
        filled_mask = ndimage.binary_fill_holes(mask_current)

        footprint = np.ones(self._settings.dilation, dtype=bool)

        return morphology.binary_dilation(filled_mask, footprint=footprint)

    def sort_slices_by_position(self, positions, image_orientation):
        """Sort DICOM slices along the patient normal derived from image orientation."""
        positions = np.array(positions, dtype=float)

        row = np.array(image_orientation[:3], dtype=float)
        col = np.array(image_orientation[3:], dtype=float)

        z_vector = np.cross(row, col)
        z_vector_n = z_vector / np.linalg.norm(z_vector)

        # Project each DICOM position onto the slice normal.
        positions_projected = np.dot(positions, z_vector_n)

        sort_indizes = np.argsort(positions_projected)

        return sort_indizes
        
    def save_dicom(self, dicom_data, image_cleaned, source_path):
        """Write the processed pixel array to a separate output folder."""
        output_folder = self._settings.output_folder
        output_folder.mkdir(parents=True, exist_ok=True)

        output_path = output_folder / source_path.name

        try:
            dicom_data.set_pixel_data(
                image_cleaned,
                photometric_interpretation=dicom_data.PhotometricInterpretation,
                bits_stored=dicom_data.BitsStored
            )

            dicom_data.save_as(output_path)

        except (OSError, ValueError, AttributeError) as error:
            print(f"Failed to save {source_path}: {error}")

    def remove_noise(self):
        """Process all DICOM slices in a folder in spatial slice order."""
        slice_data = []
        
        file_list = []
        image_position_list = []
        dicom_data_list = []
        image_orientation = None

        # Read only valid DICOM images and collect the metadata needed for slice sorting.
        for file in self._settings.input_folder.glob(self._settings.dicom_re):           
            x, dicom_data, image_orientation, image_position = self.is_dicom_image(file, image_orientation)
            if x:
                file_list.append(file)
                image_position_list.append(image_position)
                dicom_data_list.append(dicom_data)

        if not dicom_data_list:
            raise ValueError("No valid DICOM images found.")
        
        sorted_indices = self.sort_slices_by_position(image_position_list, image_orientation)
        sorted_file_list = [file_list[i] for i in sorted_indices]
        sorted_dicom_data_list = [dicom_data_list[i] for i in sorted_indices]

        last_threshold = None
        last_mask = None
        for idx, path in enumerate(sorted_file_list):

            slice_dict = {}
            mask, hu_image, image, last_threshold, labels, selected_component = self.mask_only(sorted_dicom_data_list[idx], idx, last_threshold, last_mask)
            
            last_mask = mask
            
            if self._settings.backwards_pass:
                # Buffer every slice so masks can be refined against later slices in reverse order.
                slice_dict["dicom_data"] = sorted_dicom_data_list[idx]
                slice_dict["mask"] = mask
                slice_dict["labels"] = labels
                slice_dict["image"] = image
                slice_dict["selected_component"] = selected_component
                slice_dict["path"] = path
                slice_dict["hu_image"] = hu_image
                slice_data.append(slice_dict)
            else: 
                image_cleaned = self.mask_array(image, mask, idx)                
                
                self.save_dicom(sorted_dicom_data_list[idx], image_cleaned, path)

        if self._settings.backwards_pass:
            # The reverse pass uses the already refined next slice as the spatial reference.
            for s in range(len(slice_data) - 1, -1, -1):
                mask_current = slice_data[s]["mask"]
                source_path = slice_data[s]["path"]
                dicom_data = slice_data[s]["dicom_data"]
                
                if s == len(slice_data) - 1:
                    mask_refined = mask_current
                else:
                    labels = slice_data[s]["labels"]
                    mask_after = slice_data[s+1]["mask"]
                    selected_component = slice_data[s]["selected_component"]
                    mask_refined = self.refine_mask(mask_current, slice_data[s]["hu_image"], labels, mask_after, selected_component)
                    
                    slice_data[s]["mask"] = mask_refined

                image_cleaned = self.mask_array(slice_data[s]["image"], mask_refined, s)

                self.save_dicom(dicom_data, image_cleaned, source_path)           

  
