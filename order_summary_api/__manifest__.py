{
    "name": "Delivery Summary Optimized",
    "summary": """Optimized delivery summary for large datasets""",
    "category": "",
    "version": "18.0.0.0.0",
    "license": "OEEL-1",
    "depends": ["mrp", "stock", "sale"],
    "data": [
    ],
    'assets': {
        'web.assets_frontend': [
            'order_summary_api/static/src/js/delivery_websocket.js',
        ]
    },
}
