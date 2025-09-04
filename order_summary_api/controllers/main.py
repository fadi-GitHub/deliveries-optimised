import jwt
from datetime import datetime, timedelta
from odoo import http
from odoo.http import request
from werkzeug.exceptions import Unauthorized, BadRequest
import logging

_logger = logging.getLogger(__name__)

class DeliveryAPIController(http.Controller):
    
    JWT_SECRET = "test-key"
    JWT_ALGORITHM = "HS256"
    TOKEN_EXPIRY_HOURS = 24

    def _generate_jwt_token(self, user_id):
        """Generate JWT token with expiration"""
        payload = {
            'user_id': user_id,
            'exp': datetime.utcnow() + timedelta(hours=self.TOKEN_EXPIRY_HOURS),
            'iat': datetime.utcnow()
        }
        return jwt.encode(payload, self.JWT_SECRET, algorithm=self.JWT_ALGORITHM)

    def _verify_jwt_token(self, token):
        try:
            payload = jwt.decode(token, self.JWT_SECRET, algorithms=[self.JWT_ALGORITHM])
            return payload['user_id']
        except jwt.ExpiredSignatureError:
            raise Unauthorized("Token has expired")
        except jwt.InvalidTokenError:
            raise Unauthorized("Invalid token")

    def _authenticate_request(self):
        auth_header = request.httprequest.headers.get('Authorization')
        if not auth_header or not auth_header.startswith('Bearer '):
            raise Unauthorized("Missing or invalid authorization header")
        
        token = auth_header.split(' ')[1]
        user_id = self._verify_jwt_token(token)
        request.update_env(user=user_id.get('uid'))
        return user_id.get('uid')

    @http.route('/api/v1/auth/token', type='http', auth='public', methods=['POST'], csrf=False)
    def get_auth_token(self):
        """Authenticate user and return JWT token"""
        try:
            data = request.params
            login = data.get('login')
            password = data.get('password')
            
            if not login or not password:
                return request.make_json_response({'error': 'Login and password required'}, status=400)
            
            credential = {'login': login, 'password': password, 'type': 'password'}
            uid = request.session.authenticate(request.session.db, credential)
            if not uid:
                return request.make_json_response({'error': 'Invalid credentials'}, status=401)
            
            token = self._generate_jwt_token(uid)
            
            return request.make_json_response({
                'token': token,
                'expires_in': self.TOKEN_EXPIRY_HOURS * 3600,
                'user_id': uid
            })
            
        except Exception as e:
            _logger.error(f"Authentication error: {e}")
            return request.make_json_response({'error': 'Authentication failed'}, status=500)

    @http.route('/api/v1/order-summary', type='http', auth='public', methods=['GET', 'POST'], csrf=False)
    def get_order_summary(self):
        """
        JWT-Protected endpoint for delivery summary
        Supports filters: ?delivery_ids=[1,2]&product_templates=[A,B]
        """
        try:
            # Authenticate request
            user_id = self._authenticate_request()
            
            if request.httprequest.method == 'GET':
                delivery_ids = self._parse_list_param('delivery_ids')
                product_template_ids = self._parse_list_param('product_templates')
                limit = request.httprequest.args.get('limit', type=int)
            else:
                data = request.jsonrequest
                delivery_ids = data.get('delivery_ids')
                product_template_ids = data.get('product_templates')
                limit = data.get('limit')

            if delivery_ids and not all(isinstance(x, int) for x in delivery_ids):
                raise BadRequest("delivery_ids must be a list of integers")
            
            if product_template_ids and not all(isinstance(x, int) for x in product_template_ids):
                raise BadRequest("product_templates must be a list of integers")

            env = request.env(user=user_id)
            summary_model = env['delivery.summary.optimized']
            result = summary_model.get_optimized_delivery_summary(
                delivery_ids=delivery_ids,
                product_template_ids=product_template_ids,
                limit=limit
            )

            response = {
                'success': True,
                'data': result['data'],
                'meta': {
                    'execution_time': result['execution_time'],
                    'record_count': result['record_count'],
                    'timestamp': datetime.utcnow().isoformat(),
                    'filters': {
                        'delivery_ids': delivery_ids,
                        'product_template_ids': product_template_ids,
                        'limit': limit
                    }
                }
            }

            return request.make_json_response(response)

        except (Unauthorized, BadRequest) as e:
            status = 401 if isinstance(e, Unauthorized) else 400
            return request.make_json_response({'error': str(e)}, status=status)
        except Exception as e:
            _logger.error(f"API error: {e}")
            return request.make_json_response({'error': 'Internal server error'}, status=500)

    def _parse_list_param(self, param_name):
        param_value = request.httprequest.args.get(param_name)
        if not param_value:
            return None
        
        try:
            # Handle both [1,2,3] and 1,2,3 formats
            if param_value.startswith('[') and param_value.endswith(']'):
                param_value = param_value[1:-1]
            
            return [int(x.strip()) for x in param_value.split(',') if x.strip()]
        except ValueError:
            raise BadRequest(f"Invalid format for {param_name}")
