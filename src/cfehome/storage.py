from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class TolerantManifestStaticFilesStorage(ManifestStaticFilesStorage):
    """
    Hash static filenames on collectstatic, but leave unresolved references alone.

    allauth_ui ships an input.css containing `@import "tailwindcss";`, which
    Django's CSS post-processor treats as a static file that doesn't exist.
    Without this override, collectstatic fails with a ValueError.
    """

    def hashed_name(self, name, content=None, filename=None):
        try:
            return super().hashed_name(name, content=content, filename=filename)
        except ValueError:
            return name
