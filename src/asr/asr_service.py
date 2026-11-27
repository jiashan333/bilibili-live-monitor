"""
语音转文字服务模块
支持阿里云、腾讯云等ASR API
"""
import hashlib
import hmac
import base64
import json
import time
import requests
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path
import logging

logger = logging.getLogger(__name__)


class ASRService:
    """语音转文字服务基类"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.provider = config.get('provider', 'aliyun')
        logger.info(f"ASR服务初始化: {self.provider}")

    def transcribe(self, audio_data: bytes, language: str = None) -> Optional[str]:
        """转写音频"""
        raise NotImplementedError

    def transcribe_file(self, file_path: str, language: str = None) -> Optional[str]:
        """转写音频文件"""
        try:
            with open(file_path, 'rb') as f:
                audio_data = f.read()
            return self.transcribe(audio_data, language)
        except Exception as e:
            logger.error(f"转写文件失败: {e}")
            return None


class AliyunASR(ASRService):
    """阿里云语音识别服务"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.access_key_id = config.get('api_key')
        self.access_key_secret = config.get('secret_key')
        self.app_id = config.get('app_id', '')
        self.api_url = "https://nls-ocr.cn-shanghai.aliyuncs.com/stream/asr"
        self.timeout = 120

    def generate_signature(self, params: Dict, date: str) -> str:
        """生成API签名"""
        string_to_sign = f"POST\n{self.api_url}\n{date}\n"
        canonicalized_query_string = ""
        for key in sorted(params.keys()):
            value = params[key]
            canonicalized_query_string += f"{self.url_encode(key)}={self.url_encode(str(value))}&"
        canonicalized_query_string = canonicalized_query_string[:-1]
        string_to_sign += canonicalized_query_string

        signature = base64.b64encode(
            hmac.new(
                f"{self.access_key_secret}&".encode('utf-8'),
                string_to_sign.encode('utf-8'),
                hashlib.sha1
            ).digest()
        ).decode('utf-8')

        return signature

    def url_encode(self, value: str) -> str:
        """URL编码"""
        return requests.utils.quote(value, safe='~')

    def transcribe(self, audio_data: bytes, language: str = None) -> Optional[str]:
        """转写音频"""
        try:
            date = datetime.utcnow().strftime("%a, %d %b %Y %H:%M:%S GMT")
            timestamp = int(time.time() * 1000)

            params = {
                'format': 'm4a',
                'rate': 44100,
                'enable_punctuation': 'true',
                'enable_inverse_text_normalization': 'true',
                'disfluency_filter': 'true',
                'dev_pid': '1537',  # 普通话通用模型
                'app_key': self.app_id,
                'vframe': '1',
                'timestamp': timestamp,
                'access_key_id': self.access_key_id,
                'signature_method': 'HMAC-SHA1',
                'signature_version': '1.0'
            }

            signature = self.generate_signature(params, date)

            # 构造请求头
            headers = {
                'Content-Type': 'application/octet-stream',
                'Date': date,
                'Authorization': f'OBS {self.access_key_id}:{signature}',
                'x-oss-security-token': ''
            }

            # 请求阿里云ASR API
            response = requests.post(
                self.api_url,
                headers=headers,
                data=audio_data,
                timeout=self.timeout
            )

            if response.status_code == 200:
                result = response.json()
                if result.get('code') == 200:
                    # 获取完整的识别结果
                    return self._get_full_result(result)
                else:
                    logger.error(f"阿里云ASR错误: {result}")
                    return None
            else:
                logger.error(f"ASR请求失败: {response.status_code} - {response.text}")
                return None

        except Exception as e:
            logger.error(f"阿里云ASR转写失败: {e}")
            return None

    def _get_full_result(self, initial_result: Dict) -> str:
        """获取完整的识别结果"""
        try:
            # 阿里云需要轮询获取完整结果
            request_id = initial_result.get('request_id')
            max_retries = 10
            retry_interval = 2

            for attempt in range(max_retries):
                time.sleep(retry_interval)

                # 查询识别结果
                query_url = f"https://nls-ocr.cn-shanghai.aliyuncs.com/stream/asr/result"
                params = {
                    'request_id': request_id,
                    'app_key': self.app_id
                }
                response = requests.get(query_url, params=params)

                if response.status_code == 200:
                    result = response.json()
                    if result.get('code') == 200:
                        result_text = result.get('result', '')
                        logger.info(f"获取到识别结果: {len(result_text)}字符")
                        return result_text
                    elif result.get('code') == 506:  # 任务未完成
                        continue
                    else:
                        logger.error(f"查询识别结果失败: {result}")
                        break

            logger.warning(f"未能获取完整识别结果: {request_id}")
            return ""

        except Exception as e:
            logger.error(f"获取识别结果失败: {e}")
            return ""


class TencentASR(ASRService):
    """腾讯云语音识别服务"""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.secret_id = config.get('api_key')
        self.secret_key = config.get('secret_key')
        self.region = "ap-guangzhou"
        self.api_url = f"https://{self.region}.tsinghua-ai-asr.volces.com/api/v2/tts"

    def generate_sign(self, params: Dict) -> str:
        """生成签名"""
        payload = json.dumps(params)
        secret_key = self.secret_key.encode('utf-8')
        signature = hmac.new(secret_key, payload.encode('utf-8'), hashlib.sha256).digest()
        return base64.b64encode(signature).decode('utf-8')

    def transcribe(self, audio_data: bytes, language: str = None) -> Optional[str]:
        """转写音频"""
        try:
            timestamp = int(time.time())
            headers = {
                'Content-Type': 'application/json',
                'Authorization': self._generate_authorization(timestamp)
            }

            payload = {
                'timestamp': timestamp,
                'exp': timestamp + 3600,
                'method': 'POST',
                'request_uri': self.api_url,
                'payload': base64.b64encode(audio_data).decode('utf-8')
            }

            signature = self.generate_sign(payload)

            response = requests.post(
                self.api_url,
                headers=headers,
                json=payload,
                timeout=self.timeout
            )

            if response.status_code == 200:
                result = response.json()
                if result.get('code') == 200:
                    return result.get('data', {}).get('text', '')
                else:
                    logger.error(f"腾讯云ASR错误: {result}")
                    return None
            else:
                logger.error(f"ASR请求失败: {response.status_code} - {response.text}")
                return None

        except Exception as e:
            logger.error(f"腾讯云ASR转写失败: {e}")
            return None

    def _generate_authorization(self, timestamp: int) -> str:
        """生成Authorization头"""
        sign_key = self.secret_key
        signed_str = f"host:tsinghua-ai-asr.volces.com\ntimestamp:{timestamp}"
        signature = hmac.new(
            sign_key.encode('utf-8'),
            signed_str.encode('utf-8'),
            hashlib.sha256
        ).digest()
        signature = base64.b64encode(signature).decode('utf-8')
        return f"TC3-HMAC-SHA256 Credential={self.secret_id}, SignedHeaders=host:tsinghua-ai-asr.volces.com, Signature={signature}, Timestamp={timestamp}"


class ASRManager:
    """ASR服务管理器"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.provider_name = config.get('provider', 'aliyun')
        self.language = config.get('language', 'zh-CN,en-US')
        self.batch_size = config.get('batch_size', 5)
        self._init_service()

    def _init_service(self):
        """初始化ASR服务"""
        try:
            if self.provider_name == 'aliyun':
                self.service = AliyunASR(self.config)
            elif self.provider_name == 'tencent':
                self.service = TencentASR(self.config)
            else:
                logger.error(f"不支持的ASR提供商: {self.provider_name}")
                raise ValueError(f"不支持的ASR提供商: {self.provider_name}")
            logger.info(f"ASR服务初始化成功: {self.provider_name}")
        except Exception as e:
            logger.error(f"ASR服务初始化失败: {e}")
            raise

    def transcribe_audio(self, audio_data: bytes, language: str = None) -> Optional[str]:
        """转写音频"""
        try:
            target_language = language or self.language.split(',')[0]
            logger.info(f"开始转写音频: 语言={target_language}, 大小={len(audio_data)}字节")
            transcript = self.service.transcribe(audio_data, target_language)

            if transcript:
                logger.info(f"转写完成: {len(transcript)}字符")
                return transcript
            else:
                logger.error("转写失败")
                return None
        except Exception as e:
            logger.error(f"转写音频失败: {e}")
            return None

    def transcribe_batch(self, audio_files: List[str], language: str = None) -> Dict[str, str]:
        """批量转写音频文件"""
        results = {}
        for i, file_path in enumerate(audio_files, 1):
            logger.info(f"批量转写 ({i}/{len(audio_files)}): {file_path}")
            transcript = self.transcribe_file(file_path, language)
            if transcript:
                results[file_path] = transcript
            else:
                results[file_path] = ""
        return results

    def get_service_info(self) -> Dict[str, Any]:
        """获取服务信息"""
        return {
            'provider': self.provider_name,
            'language': self.language,
            'batch_size': self.batch_size,
            'supported_languages': self.language.split(',')
        }
