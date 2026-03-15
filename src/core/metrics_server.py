"""
HTTP Server for Prometheus Metrics Endpoint
"""

from aiohttp import web
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
import asyncio
import logging
from typing import Optional

from src.core.metrics import track_error

logger = logging.getLogger(__name__)


class MetricsServer:
    """HTTP server for serving Prometheus metrics"""

    def __init__(self, host: str = '0.0.0.0', port: int = 9090):
        self.host = host
        self.port = port
        self.app: Optional[web.Application] = None
        self.runner: Optional[web.AppRunner] = None
        self.site: Optional[web.TCPSite] = None

    async def metrics_handler(self, request: web.Request) -> web.Response:
        """Handler for /metrics endpoint"""
        try:
            # Generate metrics in Prometheus format
            metrics_data = generate_latest()

            # Decode bytes to string for aiohttp (charset must be separate from content_type)
            metrics_text = metrics_data.decode('utf-8')

            return web.Response(
                text=metrics_text,
                content_type='text/plain; version=0.0.4',
                charset='utf-8',
                headers={
                    'Cache-Control': 'no-cache, no-store, must-revalidate',
                    'Pragma': 'no-cache',
                    'Expires': '0'
                }
            )
        except Exception as e:
            logger.error(f"Error generating metrics: {e}")
            return web.Response(
                text=f"Error generating metrics: {str(e)}",
                status=500
            )

    async def health_handler(self, request: web.Request) -> web.Response:
        """Handler for /health endpoint"""
        return web.Response(
            text='{"status": "healthy"}',
            content_type='application/json'
        )

    
    async def test_errors_handler(self, request: web.Request) -> web.Response:
        try:
            error_types = [
                ('DatabaseError', 'payment_handler'),
                ('TimeoutError', 'message_handler'),
                ('ValueError', 'subscription_handler'),
                ('ConnectionError', 'external_api'),
                ('KeyError', 'user_handler'),
            ]
            
            # Генерируем 50 ошибок за 60 секунд (~0.83 ошибок/сек = 50/мин)
            for i in range(50):
                error_type, handler = error_types[i % len(error_types)]
                track_error(error_type=error_type, handler=handler)
                await asyncio.sleep(1.2)  # 60s / 50 = 1.2s между ошибками
            
            return web.Response(text='OK: 50 errors generated over 60 seconds', content_type='text/plain')
        except Exception as e:
            logger.error(f"Error: {e}")
            return web.Response(text=f'Error: {e}', status=500)

    async def setup_app(self) -> web.Application:
        """Setup aiohttp application"""
        self.app = web.Application()

        # Add routes
        self.app.router.add_get('/metrics', self.metrics_handler)
        self.app.router.add_get('/health', self.health_handler)
        self.app.router.add_get('/generate_test_errors', self.test_errors_handler)

        # Add CORS headers middleware
        @web.middleware
        async def cors_middleware(request, handler):
            response = await handler(request)
            response.headers['Access-Control-Allow-Origin'] = '*'
            response.headers['Access-Control-Allow-Methods'] = 'GET, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
            return response

        self.app.middlewares.append(cors_middleware)

        return self.app

    async def start(self):
        """Start the metrics server"""
        try:
            # Setup application
            await self.setup_app()

            # Create runner
            self.runner = web.AppRunner(self.app)
            await self.runner.setup()

            # Create site
            self.site = web.TCPSite(
                self.runner,
                self.host,
                self.port,
                reuse_address=True,
                reuse_port=True
            )

            # Start site
            await self.site.start()

            logger.info(f"📊 Metrics server started on http://{self.host}:{self.port}/metrics")
            logger.info(f"🏥 Health check available on http://{self.host}:{self.port}/health")

        except Exception as e:
            logger.error(f"Failed to start metrics server: {e}")
            raise

    async def stop(self):
        """Stop the metrics server"""
        try:
            if self.site:
                await self.site.stop()
                logger.info("Metrics site stopped")

            if self.runner:
                await self.runner.cleanup()
                logger.info("Metrics runner cleaned up")

            logger.info("📊 Metrics server stopped")

        except Exception as e:
            logger.error(f"Error stopping metrics server: {e}")


# Global instance
metrics_server = MetricsServer()


async def start_metrics_server(host: str = '0.0.0.0', port: int = 9090):
    """Start the global metrics server"""
    global metrics_server
    metrics_server = MetricsServer(host, port)
    await metrics_server.start()
    return metrics_server


async def stop_metrics_server():
    """Stop the global metrics server"""
    if metrics_server:
        await metrics_server.stop()