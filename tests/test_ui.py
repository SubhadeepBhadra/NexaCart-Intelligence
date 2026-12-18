import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
try:
    from streamlit.testing.v1 import AppTest
except ImportError:AppTest=None

@unittest.skipIf(AppTest is None,"Streamlit not installed")
class UI(unittest.TestCase):
    def test_offline_chat_and_auto_review(self):
        import streamlit as st
        st.cache_resource.clear()
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,{"GEMINI_API":"","NEXACART_LANGFUSE":"0","NEXACART_SEMANTIC":"0","NEXACART_DB":str(Path(d)/"db.sqlite")}):
            at=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=20).run()
            self.assertEqual(len(at.exception),0)
            self.assertEqual(len(at.text_input),0)
            at.chat_input[0].set_value("What is the standard shipping duration?").run()
            self.assertEqual(len(at.exception),0)
            self.assertEqual(at.session_state["turns"][-1][1].route,"extractive")
            at.chat_input[0].set_value("Should I share my OTP?").run()
            self.assertEqual(len(at.exception),0)
            self.assertEqual(at.session_state["turns"][-1][1].route,"escalate")
            self.assertIn(1,at.session_state["ticket_by_turn"])
            at.sidebar.selectbox[0].set_value("pilot").run()
            at.chat_input[0].set_value("How long does standard shipping take?").run()
            self.assertEqual(at.session_state["turns"][-1][1].reason,"conflict")
            self.assertIn(2,at.session_state["ticket_by_turn"])
        st.cache_resource.clear()
