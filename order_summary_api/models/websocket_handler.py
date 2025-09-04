import logging
from odoo import models, api

_logger = logging.getLogger(__name__)

class StockMoveWebSocketHandler(models.Model):
    _inherit = 'stock.move'

    @api.model
    def create(self, vals_list):
        moves = super().create(vals_list)
        self._send_delivery_updates(moves)
        return moves

    def write(self, vals):
        result = super().write(vals)
        
        # Only send updates for state changes or quantity changes
        if any(key in vals for key in ['state', 'product_uom_qty', 'quantity']):
            self._send_delivery_updates(self)
        
        return result

    def _send_delivery_updates(self, moves):
        """Send WebSocket updates for delivery changes"""
        try:
            delivery_updates = {}
            for move in moves:
                if move.picking_id:
                    delivery_id = move.picking_id.id
                    
                    if delivery_id not in delivery_updates:
                        delivery_updates[delivery_id] = {
                            'delivery_id': delivery_id,
                            'delivery_name': move.picking_id.name,
                            'delivery_state': move.picking_id.state,
                            'updated_products': []
                        }
                    
                    product_update = {
                        'product_id': move.product_id.id,
                        'product_name': move.product_id.display_name,
                        'product_template_id': move.product_id.product_tmpl_id.id,
                        'state': move.state,
                        'product_uom_qty': move.product_uom_qty,
                        'quantity_done': move.quantity,
                        'timestamp': move.write_date.isoformat() if move.write_date else None
                    }
                    
                    delivery_updates[delivery_id]['updated_products'].append(product_update)

            # Send updates via WebSocket
            for delivery_id, update_data in delivery_updates.items():
                self._broadcast_delivery_update(update_data)

        except Exception as e:
            _logger.error(f"WebSocket update error: {e}")

    def _broadcast_delivery_update(self, update_data):
        try:
            # Use Odoo's bus mechanism for WebSocket communication
            channel = f"delivery_update_{update_data['delivery_id']}"
            message = {
                'type': 'delivery_update',
                'data': update_data
            }
            
            self.env['bus.bus']._sendone(channel, 'delivery_notification', message)
            
            # Also send to general delivery updates channel
            self.env['bus.bus']._sendone('delivery_updates_all', 'delivery_notification', message)
            
            _logger.info(f"WebSocket update sent for delivery {update_data['delivery_id']}")

        except Exception as e:
            _logger.error(f"WebSocket broadcast error: {e}")
