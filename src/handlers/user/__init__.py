"""
User handlers package.
Modular structure for user-related handlers.

Structure:
- common.py: Shared imports and utilities
- settings.py: Settings, language, notifications, support
- favorites.py: Favorite artists and producers management
- ar_access.py: A&R channel access and invite links
- pagination.py: Pagination for artists/producers lists
- partner_ad.py: Partner advertisement handlers
- back_navigation.py: Back button navigation handlers
- send_more.py: Send more files handlers
- selection.py: Artist/producer selection flow
- file_upload.py: File upload and processing
"""
from aiogram import Router

# Import sub-routers
from .settings import router as settings_router
from .favorites import router as favorites_router
from .ar_access import router as ar_access_router
from .pagination import router as pagination_router
from .partner_ad import router as partner_ad_router
from .back_navigation import router as back_navigation_router
from .send_more import router as send_more_router
from .selection import router as selection_router
from .file_upload import router as file_upload_router
from .submissions import router as submissions_router
from .moderation_panel import router as moderation_panel_router
from .ar_packs import router as ar_packs_router

# Create main router for this package
router = Router(name="user_module")

# Include sub-routers
router.include_router(settings_router)
router.include_router(favorites_router)
router.include_router(ar_access_router)
router.include_router(pagination_router)
router.include_router(partner_ad_router)
router.include_router(back_navigation_router)
router.include_router(send_more_router)
router.include_router(selection_router)
router.include_router(file_upload_router)
router.include_router(submissions_router)
router.include_router(moderation_panel_router)
router.include_router(ar_packs_router)

__all__ = [
    'router', 'settings_router', 'favorites_router', 'ar_access_router',
    'pagination_router', 'partner_ad_router', 'back_navigation_router',
    'send_more_router', 'selection_router', 'file_upload_router', 'submissions_router'
]
