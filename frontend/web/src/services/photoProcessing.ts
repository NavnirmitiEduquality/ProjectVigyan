const MAX_EVIDENCE_FILE_SIZE = 1024 * 1024
const MAX_EVIDENCE_IMAGE_DIMENSION = 1920

export async function compressEvidencePhoto(file: File): Promise<File> {
  if (file.size <= MAX_EVIDENCE_FILE_SIZE) {
    return file
  }

  let bitmap: ImageBitmap | null = null

  try {
    bitmap = await createImageBitmap(file)

    let width = bitmap.width
    let height = bitmap.height

    const scale = Math.min(
      1,
      MAX_EVIDENCE_IMAGE_DIMENSION / Math.max(width, height),
    )

    width = Math.round(width * scale)
    height = Math.round(height * scale)

    const canvas = document.createElement('canvas')
    const context = canvas.getContext('2d')

    if (!context) {
      throw new Error('Unable to prepare the photograph for upload.')
    }

    for (let attempt = 0; attempt < 6; attempt += 1) {
      canvas.width = width
      canvas.height = height

      context.drawImage(bitmap, 0, 0, width, height)

      for (const quality of [0.82, 0.72, 0.62, 0.52, 0.42]) {
        const blob = await new Promise<Blob | null>(resolve => {
          canvas.toBlob(resolve, 'image/jpeg', quality)
        })

        if (!blob) {
          throw new Error('Unable to compress the photograph.')
        }

        if (blob.size <= MAX_EVIDENCE_FILE_SIZE) {
          const filename = file.name.replace(/\.[^.]+$/, '') || 'session-evidence'

          return new File(
            [blob],
            `${filename}.jpg`,
            {
              type: 'image/jpeg',
              lastModified: Date.now(),
            },
          )
        }
      }

      width = Math.max(1, Math.round(width * 0.8))
      height = Math.max(1, Math.round(height * 0.8))
    }

    throw new Error(
      'This photograph could not be compressed below 1 MiB. Please try another photo.',
    )
  } finally {
    bitmap?.close()
  }
}
