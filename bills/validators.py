from django.core.exceptions import ValidationError
from PIL import Image

def validate_image_format(image):
    allowed_formats = ['JPEG', 'JPG', 'PNG', 'WEBP']
    # If it's a Django InMemoryUploadedFile or TemporaryUploadedFile, check extension/content type
    ext = image.name.split('.')[-1].upper()
    if ext == 'JPG':
        ext = 'JPEG'
        
    if ext not in allowed_formats:
        raise ValidationError(f"Unsupported file format. Supported formats are: {', '.join(allowed_formats)}")

def validate_image_size(image):
    max_size_mb = 10
    if image.size > max_size_mb * 1024 * 1024:
        raise ValidationError(f"Image size exceeds {max_size_mb} MB limit.")

def validate_image_integrity(image):
    try:
        # Pillow will raise an exception if it's not a valid image
        img = Image.open(image)
        img.verify()
        
        # Note: img.verify() leaves the file pointer at the end of the file or corrupted state
        # in some versions, so we should reset the file pointer for subsequent reads.
        image.seek(0)
    except Exception as e:
        raise ValidationError("Corrupted or invalid image file.")
