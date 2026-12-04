import ast
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import textwrap
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class RegressionTests(unittest.TestCase):
    def test_gms_endpoint_and_openai_endpoint(self):
        import settings

        # Windows의 시스템 환경변수는 유지합니다.
        with patch.dict(
            os.environ,
            {
                "GMS_KEY": "test-gms",
                "OPENAI_API_KEY": "test-openai",
                "GMS_BASE_URL": settings.GMS_BASE_URL,
            },
        ):
            config = settings.get_api_config()

            self.assertEqual(config["api_key"], "test-gms")
            self.assertEqual(
                config["base_url"],
                settings.GMS_BASE_URL,
            )

            embedding = settings.get_embedding_function()
            client = settings.get_openai_client()

            try:
                self.assertEqual(
                    str(embedding.client.base_url),
                    settings.GMS_BASE_URL,
                )
                self.assertEqual(
                    str(client.base_url),
                    settings.GMS_BASE_URL,
                )
            finally:
                embedding.client.close()
                client.close()

        with patch.dict(
            os.environ,
            {
                "GMS_KEY": "",
                "OPENAI_API_KEY": "test-openai",
            },
        ):
            config = settings.get_api_config()

            self.assertEqual(config["api_key"], "test-openai")
            self.assertEqual(
                config["base_url"],
                "https://api.openai.com/v1/",
            )

        with patch.dict(
            os.environ,
            {
                "GMS_KEY": "",
                "OPENAI_API_KEY": "",
            },
        ):
            with self.assertRaises(ValueError):
                settings.get_api_config()

    def test_dataset_count(self):
        from create_cafe_dataset import generate_real_cafe_dataset

        # 생성기가 실제 데이터를 덮어쓰지 않도록 임시 폴더에서 실행
        previous_directory = Path.cwd()

        with tempfile.TemporaryDirectory(
            prefix="cafe_dataset_test_",
        ) as tmp:
            try:
                os.chdir(tmp)

                with contextlib.redirect_stdout(io.StringIO()):
                    generate_real_cafe_dataset()

                generated_path = Path(tmp) / "cafes_100.json"
                generated = json.loads(
                    generated_path.read_text(encoding="utf-8")
                )

                self.assertTrue(
                    (Path(tmp) / "cafes_100.csv").is_file()
                )

            finally:
                os.chdir(previous_directory)

        current = json.loads(
            (ROOT / "cafes_100.json").read_text(
                encoding="utf-8-sig"
            )
        )

        self.assertEqual(len(generated), 110)
        self.assertEqual(len(current), 110)

        generated_ids = [cafe["id"] for cafe in generated]
        current_ids = [cafe["id"] for cafe in current]

        self.assertEqual(
            len(set(generated_ids)),
            len(generated_ids),
            "생성 데이터에 중복 카페 ID가 있습니다.",
        )
        self.assertEqual(
            len(set(current_ids)),
            len(current_ids),
            "현재 JSON에 중복 카페 ID가 있습니다.",
        )
        self.assertEqual(
            set(generated_ids),
            set(current_ids),
            "생성 데이터와 현재 JSON의 카페 ID가 다릅니다.",
        )

    def test_chat_response_access(self):
        for filename in ("app.py", "server_api.py"):
            with self.subTest(filename=filename):
                source = (ROOT / filename).read_text(
                    encoding="utf-8-sig"
                )
                tree = ast.parse(source)

                invalid_accesses = [
                    node.lineno
                    for node in ast.walk(tree)
                    if (
                        isinstance(node, ast.Attribute)
                        and node.attr == "message"
                        and isinstance(node.value, ast.Attribute)
                        and node.value.attr == "choices"
                    )
                ]

                self.assertEqual(
                    invalid_accesses,
                    [],
                    "choices.message 대신 "
                    "choices[0].message.content로 접근해야 합니다.",
                )


class PipelineTests(unittest.TestCase):
    def test_actual_chroma_upsert_and_query_without_external_api(self):
        # Chroma가 잡고 있는 파일 핸들은 별도 프로세스 종료 시 해제됩니다.
        # 실제 chroma_db와 구분되는 임시 경로만 사용합니다.
        script = textwrap.dedent(
            r"""
            import json
            import os
            from pathlib import Path
            import sys

            import chromadb
            import httpx
            from openai import OpenAI

            import settings

            db_path = Path(sys.argv[1]).resolve()
            db_path.mkdir(parents=True, exist_ok=True)

            os.environ["GMS_KEY"] = "test-gms"
            os.environ["OPENAI_API_KEY"] = "test-gms"
            os.environ["CAFE_EMBEDDING_API_KEY"] = "test-gms"
            os.environ["GMS_BASE_URL"] = settings.GMS_BASE_URL

            calls = []

            def respond(request):
                expected_url = settings.GMS_BASE_URL + "embeddings"

                assert request.method == "POST"
                assert str(request.url) == expected_url

                calls.append(str(request.url))
                body = json.loads(request.content)

                inputs = body["input"]

                if isinstance(inputs, str):
                    inputs = [inputs]

                return httpx.Response(
                    200,
                    json={
                        "object": "list",
                        "model": body["model"],
                        "data": [
                            {
                                "object": "embedding",
                                "index": index,
                                "embedding": [1.0, 0.0, 0.0],
                            }
                            for index in range(len(inputs))
                        ],
                        "usage": {
                            "prompt_tokens": 1,
                            "total_tokens": 1,
                        },
                    },
                )

            embedding = settings.get_embedding_function()

            # 실제 API 대신 메모리 안의 모의 응답만 사용
            embedding.client.close()
            embedding.client = OpenAI(
                api_key="test-gms",
                base_url=settings.GMS_BASE_URL,
                http_client=httpx.Client(
                    transport=httpx.MockTransport(respond)
                ),
            )

            client = chromadb.PersistentClient(
                path=db_path.as_posix()
            )

            collection = client.get_or_create_collection(
                name="regression_meta",
                embedding_function=embedding,
            )

            collection.upsert(
                ids=["101", "201"],
                documents=[
                    "성수동 베이커리 카페",
                    "부산 커피 전문점",
                ],
                metadatas=[
                    {"cafe_id": "101"},
                    {"cafe_id": "201"},
                ],
            )

            result = collection.query(
                query_texts=["카페"],
                n_results=1,
                where={"cafe_id": "101"},
            )

            assert collection.count() == 2
            assert result["ids"] == [["101"]]
            assert len(calls) == 2

            embedding.client.close()

            print("CHROMA_PIPELINE_OK")
            """
        )

        with tempfile.TemporaryDirectory(
            prefix="cafe_chroma_test_",
            dir=str(ROOT),
        ) as tmp:
            env = os.environ.copy()
            env["PYTHONUTF8"] = "1"
            env["CHROMA_PATH"] = tmp

            result = subprocess.run(
                [
                    sys.executable,
                    "-X",
                    "utf8",
                    "-c",
                    script,
                    str(Path(tmp) / "db"),
                ],
                cwd=str(ROOT),
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
            )

            self.assertEqual(
                result.returncode,
                0,
                "Chroma 테스트 실패\n"
                f"STDOUT:\n{result.stdout}\n"
                f"STDERR:\n{result.stderr}",
            )

            self.assertIn(
                "CHROMA_PIPELINE_OK",
                result.stdout,
            )

    def test_chunking_validation(self):
        from collect_wiki_docs import split_text

        self.assertEqual(
            split_text("abcdefgh", 4, 1),
            ["abcd", "defg", "gh"],
        )
        self.assertEqual(
            split_text("", 4, 1),
            [],
        )

        for chunk_size, overlap in (
            (0, 0),
            (4, -1),
            (4, 4),
            (4, 5),
        ):
            with self.subTest(
                chunk_size=chunk_size,
                overlap=overlap,
            ):
                with self.assertRaises(ValueError):
                    split_text(
                        "abc",
                        chunk_size,
                        overlap,
                    )


if __name__ == "__main__":
    unittest.main()