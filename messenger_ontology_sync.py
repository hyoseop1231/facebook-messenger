#!/usr/bin/env python3
"""
Facebook Messenger → Neo4j 온톨로지 동기화

노드:
- MessengerThread (대화방)
- MessengerUser (사용자)
- MessengerMessage (메시지)
- MessengerMedia (미디어/첨부파일)

관계:
- PARTICIPANT_IN (User → Thread)
- SENT (User → Message)
- IN_THREAD (Message → Thread)
- CONTAINS (Message → Media)

증분 업데이트:
    python messenger_ontology_sync.py --incremental
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path.home() / 'Development/Kitech_mail'))
from dotenv import load_dotenv
load_dotenv(dotenv_path=str(Path.home() / 'Development/Kitech_mail/.env'))

import json
import asyncio
import argparse
import hashlib
from collections import defaultdict
from datetime import datetime
from typing import Any

from src.graph.neo4j_store import Neo4jGraphStore
from src.graph.schema import OntologyObject, OntologyEdge


class MessengerOntologySync:
    def __init__(self):
        self.store = Neo4jGraphStore()
        self.output_dir = Path("output")
        self.my_name = "효섭"
        self.thread_name = "마눌 (박보다)"
        
    def load_backup(self, filename: str = "backup_bomi_all.json") -> dict:
        """백업 파일 로드"""
        filepath = self.output_dir / filename
        with open(filepath, 'r', encoding='utf-8') as f:
            return json.load(f)

    @staticmethod
    def _stable_numeric_id(raw_value: str, digits: int = 8) -> str:
        normalized = raw_value.strip().casefold()
        digest = hashlib.sha256(normalized.encode('utf-8')).hexdigest()
        numeric = int(digest[:16], 16) % (10 ** digits)
        return f"{numeric:0{digits}d}"

    @staticmethod
    def _message_canonical_key(message: dict[str, Any], thread_id: str) -> str:
        payload = {
            'thread_id': thread_id,
            'timestamp_ms': int(message.get('timestamp_ms', 0) or 0),
            'sender': str(message.get('sender', '') or ''),
            'sender_name': str(message.get('sender_name', '') or ''),
            'text': str(message.get('text', '') or ''),
            'datetime': str(message.get('datetime', '') or ''),
            'source': str(message.get('source', 'messenger') or 'messenger'),
        }
        return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'))

    @staticmethod
    def _stable_message_fingerprint(canonical_key: str) -> str:
        return hashlib.sha256(canonical_key.encode('utf-8')).hexdigest()[:16]
    
    def extract_users(self, data: dict) -> dict[str, dict]:
        """사용자 추출"""
        users = {}
        
        for participant in data.get('participants', []):
            # participant는 이름 문자열
            participant_name = str(participant)
            is_me = self.my_name in participant_name or 'Hyo-Seop' in participant_name
            user_id = f"fb_user_{self._stable_numeric_id(participant_name)}"
            
            users[participant_name] = {
                'id': user_id,
                'name': participant_name,
                'is_me': is_me,
                'source': 'facebook_messenger'
            }
        
        return users
    
    def extract_messages(self, data: dict) -> list[dict]:
        """메시지 추출 (안정 fingerprint 기반 ID 생성)"""
        messages = []
        thread_id = data.get('thread_id', 'bomi_thread')
        raw_messages = data.get('messages', [])

        canonical_keys = []
        fingerprints = []
        ts_key_groups: dict[int, set[str]] = defaultdict(set)

        for msg in raw_messages:
            ts = int(msg.get('timestamp_ms', 0) or 0)
            canonical_key = self._message_canonical_key(msg, thread_id)
            fingerprint = self._stable_message_fingerprint(canonical_key)

            canonical_keys.append(canonical_key)
            fingerprints.append(fingerprint)
            ts_key_groups[ts].add(canonical_key)

        ts_key_slot_map: dict[int, dict[str, int]] = {
            ts: {key: slot for slot, key in enumerate(sorted(keys))}
            for ts, keys in ts_key_groups.items()
        }
        fp_occurrence: defaultdict[tuple[int, str], int] = defaultdict(int)

        for idx, msg in enumerate(raw_messages):
            ts = int(msg.get('timestamp_ms', 0) or 0)
            canonical_key = canonical_keys[idx]
            fingerprint = fingerprints[idx]
            slot = ts_key_slot_map.get(ts, {}).get(canonical_key, 0)
            msg_id_base = f"fb_msg_{ts}" if slot == 0 else f"fb_msg_{ts}_{slot}"

            duplicate_seq = fp_occurrence[(ts, fingerprint)]
            fp_occurrence[(ts, fingerprint)] += 1
            msg_id = msg_id_base if duplicate_seq == 0 else f"{msg_id_base}_{duplicate_seq}"

            msg_data = {
                'id': msg_id,
                'fingerprint': fingerprint,
                'sender': msg.get('sender', 'Unknown'),
                'sender_name': msg.get('sender_name', ''),
                'text': msg.get('text', ''),
                'timestamp_ms': ts,
                'datetime': msg.get('datetime', ''),
                'source': msg.get('source', 'messenger'),
                'thread_id': thread_id,
                'original_idx': idx
            }
            messages.append(msg_data)
        
        return messages
    
    async def sync_to_neo4j(self, incremental: bool = False, since_ts: int = None) -> dict[str, int]:
        """Neo4j에 동기화"""
        stats = {'users': 0, 'threads': 0, 'messages': 0, 'edges': 0}
        
        # 데이터 로드
        print("📂 백업 데이터 로드 중...")
        data = self.load_backup()
        
        users = self.extract_users(data)
        messages = self.extract_messages(data)
        
        # 증분 업데이트: since_ts 이후 메시지만
        if incremental and since_ts:
            messages = [m for m in messages if m['timestamp_ms'] > since_ts]
            print(f"   증분 모드: {since_ts} 이후 메시지 {len(messages)}개")
        
        print(f"   사용자: {len(users)}명")
        print(f"   메시지: {len(messages):,}개")
        
        now = datetime.now().isoformat()
        thread_id = data.get('thread_id', 'messenger_bomi')
        
        # 1. 대화방 노드
        print("\n💬 대화방 노드 생성...")
        thread_node = OntologyObject(
            id=f"messenger_thread:{thread_id}",
            type="MessengerThread",
            properties={
                "name": data.get('thread_name', self.thread_name),
                "participants": ','.join(data.get('participants', [])),
                "total_messages": str(data.get('total_messages', 0)),
                "date_from": data.get('date_range', {}).get('from', ''),
                "date_to": data.get('date_range', {}).get('to', ''),
                "source": "facebook_messenger"
            },
            created_at=now,
            updated_at=now
        )
        self.store.add_node(thread_node)
        stats['threads'] += 1
        
        # 2. 사용자 노드 + PARTICIPANT_IN 관계
        print("\n👤 사용자 노드 생성...")
        for name, user in users.items():
            user_node = OntologyObject(
                id=f"messenger_user:{user['id']}",
                type="MessengerUser",
                properties={
                    "name": user['name'],
                    "is_me": str(user['is_me']),
                    "source": "facebook_messenger"
                },
                created_at=now,
                updated_at=now
            )
            self.store.add_node(user_node)
            stats['users'] += 1
            
            # PARTICIPANT_IN 관계
            edge = OntologyEdge(
                source=f"messenger_user:{user['id']}",
                target=f"messenger_thread:{thread_id}",
                relation="PARTICIPANT_IN",
                properties={},
                created_at=now
            )
            self.store.add_edge(edge)
            stats['edges'] += 1
        
        # 3. 메시지 노드 + SENT/IN_THREAD 관계
        print("\n💌 메시지 노드 생성 (배치 처리)...")
        batch_size = 500
        for i in range(0, len(messages), batch_size):
            batch = messages[i:i+batch_size]
            print(f"   배치 {i//batch_size + 1}/{(len(messages)-1)//batch_size + 1}: {len(batch)}개")
            
            for msg in batch:
                # 메시지 노드
                msg_node = OntologyObject(
                    id=msg['id'],
                    type="MessengerMessage",
                    properties={
                        "text": msg['text'][:500] if msg['text'] else '',
                        "timestamp_ms": str(msg['timestamp_ms']),
                        "datetime": msg['datetime'],
                        "source": msg['source'],
                        "thread_id": msg['thread_id']
                    },
                    created_at=now,
                    updated_at=now
                )
                self.store.add_node(msg_node)
                stats['messages'] += 1
                
                # SENT 관계 (User → Message)
                sender_user = None
                for name, user in users.items():
                    if user['name'] == msg['sender'] or name in msg['sender']:
                        sender_user = user
                        break
                
                if sender_user:
                    edge_sent = OntologyEdge(
                        source=f"messenger_user:{sender_user['id']}",
                        target=msg['id'],
                        relation="SENT",
                        properties={},
                        created_at=now
                    )
                    self.store.add_edge(edge_sent)
                    stats['edges'] += 1
                
                # IN_THREAD 관계 (Message → Thread)
                edge_thread = OntologyEdge(
                    source=msg['id'],
                    target=f"messenger_thread:{thread_id}",
                    relation="IN_THREAD",
                    properties={},
                    created_at=now
                )
                self.store.add_edge(edge_thread)
                stats['edges'] += 1
        
        print(f"\n✅ 동기화 완료!")
        return stats


async def main():
    parser = argparse.ArgumentParser(description="Facebook Messenger → Neo4j 온톨로지 동기화")
    parser.add_argument("--incremental", action="store_true", help="증분 업데이트")
    parser.add_argument("--since", type=int, help="이 타임스탬프 이후만 (ms)")
    args = parser.parse_args()
    
    syncer = MessengerOntologySync()
    
    stats = await syncer.sync_to_neo4j(
        incremental=args.incremental,
        since_ts=args.since
    )
    
    print(f"\n📊 동기화 통계:")
    print(f"   사용자: {stats['users']:,}명")
    print(f"   대화방: {stats['threads']:,}개")
    print(f"   메시지: {stats['messages']:,}개")
    print(f"   관계: {stats['edges']:,}개")
    
    # 마지막 타임스탬프 저장 (다음 증분 업데이트용)
    last_ts = int(datetime.now().timestamp() * 1000)
    with open('output/last_sync_timestamp.json', 'w') as f:
        json.dump({'last_sync_ms': last_ts, 'synced_at': datetime.now().isoformat()}, f)
    print(f"\n📝 마지막 동기화 시간: {last_ts}")


if __name__ == "__main__":
    asyncio.run(main())
