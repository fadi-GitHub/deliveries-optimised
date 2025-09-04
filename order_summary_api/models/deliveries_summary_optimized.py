from odoo import models, api
import time
import logging

_logger = logging.getLogger(__name__)

class DeliverySummaryOptimized(models.Model):
    _name = 'delivery.summary.optimized'
    _description = 'Optimized Delivery Summary for Large Datasets'
    _auto = False
    
    @api.model
    def get_optimized_delivery_summary(self, delivery_ids=None, product_template_ids=None, limit=None):
        """
        Single-query computation for ordered/manufactured/delivered qty across variants/templates
        Optimized for 50k+ product lines
        """
        start_time = time.time()
        
        # Build dynamic WHERE conditions
        where_conditions = ["sp.state in ('assigned', 'done')"]
        params = []
        
        if delivery_ids:
            where_conditions.append("sp.id = ANY(%s)")
            params.append(delivery_ids)
            
        if product_template_ids:
            where_conditions.append("pt.id = ANY(%s)")
            params.append(product_template_ids)
        
        where_clause = " AND ".join(where_conditions)
        limit_clause = f"LIMIT {limit}" if limit else ""
        
        # Optimized single query with CTEs for better performance
        query = f"""
        WITH delivery_stats AS (
            SELECT 
                pt.id as product_template_id,
                pp.id as product_id,
                sp.id as delivery_id,
                pt.name as template_name,
                pp.default_code as product_code,
                sp.name as delivery_name,
                sp.state as delivery_state,
                sp.scheduled_date
            FROM stock_picking sp
            JOIN stock_move sm ON sm.picking_id = sp.id
            JOIN product_product pp ON pp.id = sm.product_id
            JOIN product_template pt ON pt.id = pp.product_tmpl_id
            WHERE {where_clause}
        ),
        quantity_aggregates AS (
            SELECT 
                ds.product_template_id,
                ds.product_id,
                ds.delivery_id,
                ds.template_name,
                ds.product_code,
                ds.delivery_name,
                ds.delivery_state,
                ds.scheduled_date,
                
                -- Ordered quantities from sale orders
                COALESCE(SUM(sol.product_uom_qty), 0) as ordered_qty,
                
                -- Manufactured quantities from MO
                COALESCE(SUM(CASE 
                    WHEN mo.state = 'done' THEN mo.product_qty 
                    ELSE 0 
                END), 0) as manufactured_qty,
                
                -- Delivered quantities (done moves)
                COALESCE(SUM(CASE 
                    WHEN sm.state = 'done' THEN sm.product_uom_qty 
                    ELSE 0 
                END), 0) as delivered_qty,
                
                -- Pending quantities (assigned but not done)
                COALESCE(SUM(CASE 
                    WHEN sm.state = 'assigned' THEN sm.product_uom_qty 
                    ELSE 0 
                END), 0) as pending_qty
                
            FROM delivery_stats ds
            LEFT JOIN stock_move sm ON sm.product_id = ds.product_id 
                AND sm.picking_id = ds.delivery_id
            LEFT JOIN sale_order_line sol ON sol.product_id = ds.product_id
                AND EXISTS (
                    SELECT 1 FROM stock_picking sp2 
                    WHERE sp2.sale_id = sol.order_id 
                    AND sp2.id = ds.delivery_id
                )
            LEFT JOIN mrp_production mo ON mo.product_id = ds.product_id
                AND EXISTS (
                    SELECT 1 FROM stock_move sm2 
                    WHERE sm2.production_id = mo.id 
                    AND sm2.picking_id = ds.delivery_id
                )
            GROUP BY 
                ds.product_template_id, ds.product_id, ds.delivery_id,
                ds.template_name, ds.product_code, ds.delivery_name,
                ds.delivery_state, ds.scheduled_date
        )
        SELECT * FROM quantity_aggregates
        ORDER BY template_name, product_code, scheduled_date
        {limit_clause}
        """
        
        self.env.cr.execute(query, params)
        results = self.env.cr.dictfetchall()
        
        execution_time = time.time() - start_time
        _logger.info(f"Delivery summary query executed in {execution_time:.3f}s for {len(results)} records")
        
        return {
            'data': results,
            'execution_time': execution_time,
            'record_count': len(results)
        }
