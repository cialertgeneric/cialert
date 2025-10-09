"""
FAISS Index Creation for CI Alerts Database

This script creates a FAISS vector index from the CI alerts database for semantic search.
It indexes all relevant fields (company, item, category, summary, tags, etc.) to enable
natural language querying of pharmaceutical regulatory alerts.

Usage:
    python tools/create_faiss_index.py

Requirements:
    - faiss-cpu
    - sentence-transformers
    - langchain-community
    - pandas
    - sqlite3
"""

import os
import sys
import sqlite3
import pandas as pd
from typing import List, Dict, Any
from datetime import datetime

# Add parent directory to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from langchain_community.vectorstores import FAISS
from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_core.documents import Document


class FAISSIndexCreator:
    """
    Creates and manages FAISS vector index for CI alerts database.
    """

    def __init__(
        self,
        db_path: str = "data/ci_alerts.db",
        index_path: str = "data/faiss_index",
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    ):
        """
        Initialize FAISS index creator.

        Args:
            db_path (str): Path to SQLite database
            index_path (str): Path where FAISS index will be saved
            model_name (str): HuggingFace model name for embeddings
        """
        self.db_path = db_path
        self.index_path = index_path
        self.model_name = model_name

        print(f"🚀 Initializing FAISS Index Creator")
        print(f"   Database: {db_path}")
        print(f"   Index Path: {index_path}")
        print(f"   Embedding Model: {model_name}")

        # Initialize embeddings model
        print(f"\n📥 Loading embedding model...")
        self.embeddings = HuggingFaceEmbeddings(
            model_name=model_name,
            model_kwargs={'device': 'cpu'},
            encode_kwargs={'normalize_embeddings': True}
        )
        print(f"✅ Embedding model loaded successfully")

    def load_database_records(self) -> pd.DataFrame:
        """
        Load all records from CI alerts database.

        Returns:
            pd.DataFrame: All records from ci_alerts table
        """
        print(f"\n📊 Loading records from database...")

        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"Database not found at {self.db_path}")

        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("SELECT * FROM ci_alerts", conn)
        conn.close()

        print(f"✅ Loaded {len(df)} records from database")
        return df

    def create_document(self, row: pd.Series) -> Document:
        """
        Create a LangChain Document from a database row.

        Args:
            row (pd.Series): Database row

        Returns:
            Document: LangChain document with combined text and metadata
        """
        # Safely get values with defaults
        def safe_get(key, default='N/A'):
            try:
                val = row.get(key, default)
                return val if pd.notna(val) and val != '' else default
            except:
                return default

        # Map source acronyms to full names for better semantic search
        source_map = {
            'FDA': 'FDA Food and Drug Administration United States America US American',
            'EMA': 'EMA European Medicines Agency Europe European Union EU',
            'EMA EPAR': 'EMA EPAR European Medicines Agency Europe European Union EU Public Assessment Report',
            'AEMPS': 'AEMPS Spanish Agency of Medicines and Medical Devices Spain Spanish CIMA',
            'AEMPS CIMA Medicine Center': 'AEMPS CIMA Spanish Agency of Medicines and Medical Devices Spain Spanish',
            'DMA': 'DMA Danish Medicines Agency Denmark Danish Lægemiddelstyrelsen',
            'FIMEA': 'FIMEA Finnish Medicines Agency Finland Finnish Fimea',
            'CBG': 'CBG Medicines Evaluation Board Netherlands Dutch Holland',
            'AIFA': 'AIFA Italian Medicines Agency Italy Italian Agenzia Italiana del Farmaco',
            'MPA': 'MPA Medical Products Agency Sweden Swedish Läkemedelsverket'
        }

        source = safe_get('source')
        source_text = source_map.get(source, source)

        # Combine all searchable fields into rich text
        combined_text = f"""
Company: {safe_get('company')}
Product/Item: {safe_get('item')}
Item Class: {safe_get('item_class')}
Category: {safe_get('category')}
Source Agency: {source_text}
Regulatory Agency: {source}
Date: {safe_get('date')}
Event Type: {safe_get('event_type')}
Tags: {safe_get('tags')}
Risk Flags: {safe_get('risk_flags')}
Critical: {'Yes' if safe_get('is_critical', 0) else 'No'}
Confidence Score: {safe_get('confidence_score', 0)}

Summary:
{safe_get('summary', 'No summary available')}
""".strip()

        # Create document with metadata (using composite key: date, company, item)
        doc = Document(
            page_content=combined_text,
            metadata={
                "date": str(safe_get('date', '')),
                "company": str(safe_get('company', '')),
                "item": str(safe_get('item', '')),
                "item_class": str(safe_get('item_class', '')),
                "category": str(safe_get('category', '')),
                "source": str(safe_get('source', '')),
                "url": str(safe_get('url', '')),
                "is_critical": bool(safe_get('is_critical', 0)),
                "confidence_score": float(safe_get('confidence_score', 0)),
                "alert_type": str(safe_get('alert_type', '')),
                "version": int(safe_get('version', 1))
            }
        )

        return doc

    def create_documents(self, df: pd.DataFrame) -> List[Document]:
        """
        Create LangChain documents from DataFrame.

        Args:
            df (pd.DataFrame): Database records

        Returns:
            List[Document]: List of LangChain documents
        """
        print(f"\n📝 Creating documents from records...")
        print(f"   Filtering out records with alert_type = 'Market'...")

        # Filter out records with alert_type = "Market"
        df_filtered = df[df['alert_type'] != 'Market'].copy()
        print(f"   Filtered from {len(df)} to {len(df_filtered)} records (excluded {len(df) - len(df_filtered)} 'Market' alerts)")

        documents = []
        for idx, row in df_filtered.iterrows():
            try:
                doc = self.create_document(row)
                documents.append(doc)

                # Progress indicator
                if (idx + 1) % 100 == 0:
                    print(f"   Processed {idx + 1}/{len(df_filtered)} records...")

            except Exception as e:
                print(f"⚠️  Warning: Failed to process record {row.get('id', idx)}: {e}")
                continue

        print(f"✅ Created {len(documents)} documents (excluding 'Market' alert types)")
        return documents

    def create_index(self, documents: List[Document]) -> FAISS:
        """
        Create FAISS index from documents.

        Args:
            documents (List[Document]): List of documents to index

        Returns:
            FAISS: FAISS vector store
        """
        print(f"\n🔨 Creating FAISS index...")
        print(f"   This may take a few minutes depending on the number of records...")

        # Create FAISS index
        vectorstore = FAISS.from_documents(
            documents=documents,
            embedding=self.embeddings
        )

        print(f"✅ FAISS index created successfully")
        return vectorstore

    def save_index(self, vectorstore: FAISS):
        """
        Save FAISS index to disk.

        Args:
            vectorstore (FAISS): FAISS vector store to save
        """
        print(f"\n💾 Saving FAISS index to {self.index_path}...")

        # Create directory if it doesn't exist
        os.makedirs(os.path.dirname(self.index_path), exist_ok=True)

        # Save the index
        vectorstore.save_local(self.index_path)

        print(f"✅ FAISS index saved successfully")

    def load_index(self) -> FAISS:
        """
        Load existing FAISS index from disk.

        Returns:
            FAISS: Loaded FAISS vector store
        """
        print(f"\n📂 Loading FAISS index from {self.index_path}...")

        if not os.path.exists(self.index_path):
            raise FileNotFoundError(f"FAISS index not found at {self.index_path}")

        vectorstore = FAISS.load_local(
            self.index_path,
            self.embeddings,
            allow_dangerous_deserialization=True
        )

        print(f"✅ FAISS index loaded successfully")
        return vectorstore

    def test_search(self, vectorstore: FAISS, query: str = "FDA authorization", k: int = 5):
        """
        Test the FAISS index with a sample query.

        Args:
            vectorstore (FAISS): FAISS vector store
            query (str): Test query
            k (int): Number of results to return
        """
        print(f"\n🔍 Testing FAISS index with query: '{query}'")

        results = vectorstore.similarity_search(query, k=k)

        print(f"\n📊 Found {len(results)} results:")
        print("=" * 80)

        for idx, result in enumerate(results, 1):
            print(f"\n{idx}. Company: {result.metadata.get('company', 'N/A')}")
            print(f"   Product: {result.metadata.get('item', 'N/A')}")
            print(f"   Category: {result.metadata.get('category', 'N/A')}")
            print(f"   Source: {result.metadata.get('source', 'N/A')}")
            print(f"   Critical: {result.metadata.get('is_critical', False)}")
            print(f"   Preview: {result.page_content[:150]}...")
            print("-" * 80)

    def run(self, test_query: str = None):
        """
        Main execution flow to create FAISS index.

        Args:
            test_query (str): Optional test query to run after index creation
        """
        start_time = datetime.now()

        try:
            # Step 1: Load database records
            df = self.load_database_records()

            # Step 2: Create documents
            documents = self.create_documents(df)

            if not documents:
                print("❌ No documents created. Exiting.")
                return

            # Step 3: Create FAISS index
            vectorstore = self.create_index(documents)

            # Step 4: Save index
            self.save_index(vectorstore)

            # Step 5: Test the index (optional)
            if test_query:
                self.test_search(vectorstore, query=test_query)

            # Summary
            end_time = datetime.now()
            duration = (end_time - start_time).total_seconds()

            print(f"\n{'=' * 80}")
            print(f"✅ FAISS Index Creation Complete!")
            print(f"{'=' * 80}")
            print(f"   Total Records Indexed: {len(documents)}")
            print(f"   Index Location: {self.index_path}")
            print(f"   Embedding Model: {self.model_name}")
            print(f"   Time Taken: {duration:.2f} seconds")
            print(f"{'=' * 80}")

        except Exception as e:
            print(f"\n❌ Error during index creation: {e}")
            raise


def update_existing_index(
    new_records: List[Dict[str, Any]],
    index_path: str = "data/faiss_index",
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
):
    """
    Update existing FAISS index with new records.

    Args:
        new_records (List[Dict]): List of new records to add
        index_path (str): Path to existing FAISS index
        model_name (str): Embedding model name
    """
    print(f"\n🔄 Updating existing FAISS index...")

    # Initialize embeddings
    embeddings = HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={'device': 'cpu'},
        encode_kwargs={'normalize_embeddings': True}
    )

    # Load existing index
    vectorstore = FAISS.load_local(
        index_path,
        embeddings,
        allow_dangerous_deserialization=True
    )

    # Create documents for new records
    creator = FAISSIndexCreator(index_path=index_path, model_name=model_name)
    new_docs = []
    for record in new_records:
        doc = creator.create_document(pd.Series(record))
        new_docs.append(doc)

    # Add to index
    vectorstore.add_documents(new_docs)

    # Save updated index
    vectorstore.save_local(index_path)

    print(f"✅ Added {len(new_docs)} new records to FAISS index")


if __name__ == "__main__":
    # Configuration
    DB_PATH = "data/ci_alerts.db"
    INDEX_PATH = "data/faiss_index"
    MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
    TEST_QUERY = "FDA authorization for cardiovascular drugs"

    # Create FAISS index
    creator = FAISSIndexCreator(
        db_path=DB_PATH,
        index_path=INDEX_PATH,
        model_name=MODEL_NAME
    )

    # Run the indexing process
    creator.run(test_query=TEST_QUERY)

    print("\n💡 To use this index in your application:")
    print("   from langchain_community.vectorstores import FAISS")
    print("   from langchain_community.embeddings import HuggingFaceEmbeddings")
    print()
    print("   embeddings = HuggingFaceEmbeddings(model_name='sentence-transformers/all-MiniLM-L6-v2')")
    print(f"   vectorstore = FAISS.load_local('{INDEX_PATH}', embeddings, allow_dangerous_deserialization=True)")
    print("   results = vectorstore.similarity_search('your query', k=5)")
