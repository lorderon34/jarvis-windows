import unittest
from unittest.mock import patch
import socket
from online import public_get, read_page, search


class InternetTest(unittest.TestCase):
    def test_local_network_and_credentials(self):
        with patch("online.socket.getaddrinfo",return_value=[(socket.AF_INET,socket.SOCK_STREAM,6,"",("127.0.0.1",443))]):
            for url in ("https://test.example","http://example.org","https://u:p@example.org","file:///C:/file","https://example.org:9999"):
                with self.subTest(url=url),self.assertRaises(ValueError):
                    public_get(url)

    def test_visible_page_text(self):
        with patch("online.public_get",return_value=("https://example.org","text/html","utf-8",b"<style>hidden</style><p>Sample</p>")):
            self.assertEqual(read_page("https://example.org"),"https://example.org\n\nSample")

    def test_result_links(self):
        rss=b'<rss><channel><item><title>A</title><link>https://example.org</link><description>Snippet</description></item></channel></rss>'
        with patch("online.public_get",return_value=("","text/xml","utf-8",rss)):
            self.assertEqual(search("python")[0]["url"],"https://example.org")
