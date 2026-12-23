"""Exercise real image postprocessing with deterministic CPU model doubles."""
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image
import torch

from image_processing.background import model as birefnet
from image_processing.enhancement import model as enhancement


def make_pipeline(dat2):
    # Bypass constructors that load checkpoints and initialize face detection.
    pipeline = enhancement.Dat2Gfpgan.__new__(enhancement.Dat2Gfpgan)
    pipeline.device = torch.device("cpu")
    pipeline.dat2 = dat2
    faces = enhancement.FaceRestorer.__new__(enhancement.FaceRestorer)
    pipeline.faces = faces
    return pipeline, faces


class ModelOutputTests(unittest.TestCase):
    def setUp(self):
        self.dat2 = Mock()
        self.pipeline, self.faces = make_pipeline(self.dat2)
        self.faces.device = torch.device("cpu")
        self.faces.helper = Mock(all_landmarks_5=[])
        self.faces.gfpgan = Mock()
        seed = patch.object(enhancement, "seed_image")
        seed.start()
        self.addCleanup(seed.stop)

    def test_birefnet_uses_final_logits_and_restores_original_size(self):
        image = Image.new("RGB", (9, 4), (255, 0, 0))
        logits = torch.tensor([[[[-100., 0., 100.]]]])
        model = Mock(return_value=[torch.zeros_like(logits), logits])
        model.parameters.return_value = iter([torch.empty(0)])
        mask = birefnet.predict_mask(model, image)
        tensor, = model.call_args.args
        self.assertEqual(tuple(tensor.shape), (1, 3, 1024, 1024))
        torch.testing.assert_close(tensor[0, :, 0, 0], torch.tensor([
            (1 - 0.485) / 0.229, -0.456 / 0.224, -0.406 / 0.225,
        ]))
        self.assertEqual((mask.mode, mask.size), ("L", image.size))
        self.assertEqual([mask.getpixel((x, 2)) for x in (0, 4, 8)], [0, 127, 255])
        self.assertTrue(0 < mask.getpixel((2, 2)) < 127)

    def test_dat2_clamps_rgb_and_skips_restoration_without_faces(self):
        image = Image.new("RGB", (3, 2), (255, 0, 0))
        output = torch.tensor([1.5, 0.5, -0.5]).view(1, 3, 1, 1).expand(1, 3, 8, 12)
        self.dat2.return_value = output
        result = self.pipeline.upscale(image)
        tensor, = self.dat2.call_args.args
        self.assertEqual(tuple(tensor.shape), (1, 3, 2, 3))
        self.assertEqual(tensor[0, :, 0, 0].tolist(), [1., 0., 0.])
        self.assertEqual((result.mode, result.size), ("RGB", (12, 8)))
        self.assertEqual(result.tobytes(), bytes([255, 127, 0]) * 12 * 8)
        self.faces.gfpgan.assert_not_called()
        self.faces.helper.face_parse.assert_not_called()

    def test_gfpgan_converts_bgr_crop_to_rgb_and_clamps_restored_pixels(self):
        crop = np.full((512, 512, 3), (0, 0, 255), dtype=np.uint8)
        self.faces.gfpgan.return_value = torch.tensor([1.2, 0.5, -1.]).view(1, 3, 1, 1).expand(1, 3, 512, 512)
        restored = self.faces._restore_face(crop)
        tensor, = self.faces.gfpgan.call_args.args
        self.assertEqual(tuple(tensor.shape), (1, 3, 512, 512))
        self.assertEqual(tensor[0, :, 0, 0].tolist(), [1., 0., 0.])
        self.assertEqual(restored.dtype, np.uint8)
        self.assertEqual(restored.shape, crop.shape)
        self.assertEqual(restored[0, 0].tolist(), [0, 127, 255])

    def test_restored_face_is_blended_only_inside_transformed_mask(self):
        image = Image.new("RGB", (160, 128), "blue")
        self.dat2.return_value = torch.zeros(1, 3, 512, 640)
        self.dat2.return_value[:, 2] = 1
        helper = self.faces.helper
        helper.all_landmarks_5 = [object()]
        helper.cropped_faces = [np.zeros((512, 512, 3), dtype=np.uint8)]
        helper.inverse_affine_matrices = [np.float32([[1, 0, 64], [0, 1, 0]])]
        self.faces.gfpgan.return_value = torch.zeros(1, 3, 512, 512)
        self.faces.gfpgan.return_value[:, 0] = 1
        scores = torch.zeros(1, 19, 512, 512)
        scores[:, 1, 128:384, 128:384] = 1  # Skin
        scores[:, 16, 300:384, 128:384] = 2  # Clothing
        scores[:, 17, 128:180, 128:384] = 2  # Hair
        helper.face_parse.return_value = [scores]
        result = self.pipeline.upscale(image)
        self.faces.gfpgan.assert_called_once()
        helper.face_parse.assert_called_once()
        self.assertEqual(result.getpixel((320, 256)), (255, 0, 0))
        for point in ((160, 256), (320, 150), (320, 350), (600, 256)):
            self.assertEqual(result.getpixel(point), (0, 0, 255))
        red, green, blue = result.getpixel((192, 256))
        self.assertTrue(0 < red < blue < 255)
        self.assertEqual(green, 0)
