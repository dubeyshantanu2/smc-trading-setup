import sys
import os
import unittest
from unittest.mock import patch, MagicMock

# Ensure src is in the python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import get_option_chain 
from src.data.dhan_oi_fetcher 

class TestDhanOIFetcher(unittest.TestCase):
    @patch('src.data.dhan_oi_fetcher.requests.post')
    def test_get_option_chain_success(self, mock_post):
        mock_response = MagicMock()
        mock_response.json.return_value = {"status": "success", "data": {"oc": {}}}
        mock_response.raise_for_status.return_value = None
        mock_post.return_value = mock_response

        result = get_option_chain(
            client_id="test_client",
            access_token="test_token",
            scrip=13,
            segment="IDX_I",
            expiry="2024-10-31"
        )
        
        self.assertEqual(result["status"], "success")
        
        # Verify the request arguments
        mock_post.assert_called_once()
        args, kwargs = mock_post.call_args
        self.assertEqual(args[0], "https://api.dhan.co/v2/optionchain")
        self.assertEqual(kwargs['headers']['access-token'], "test_token")
        self.assertEqual(kwargs['headers']['client-id'], "test_client")
        self.assertEqual(kwargs['json']['UnderlyingScrip'], 13)
        self.assertEqual(kwargs['json']['UnderlyingSeg'], "IDX_I")
        self.assertEqual(kwargs['json']['Expiry'], "2024-10-31")

if __name__ == '__main__':
    unittest.main()
