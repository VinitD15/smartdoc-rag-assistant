import pandas as pd
import time
from pathlib import Path
from typing import List, Dict, Optional

from core.config import Config


class ExcelProcessor:
    """Process Excel and CSV files"""
    
    def __init__(self):
        self.config = Config()
        print("✓ Excel Processor initialized")
    
    def process(self, filepath: str) -> Dict:

        start_time = time.time()
        
        print(f"\n{'='*70}")
        print(f" EXCEL PROCESSOR")
        print(f"{'='*70}")
        print(f"File: {Path(filepath).name}")
        
        result = {
            'text': '',
            'chunks': [],
            'tables': [],
            'metadata': {},
            'dataframes': [],
            'processing_time': 0
        }
        
        try:
            file_ext = Path(filepath).suffix.lower()
            
            # Read file based on extension
            if file_ext == '.csv':
                df = pd.read_csv(filepath)
                result['metadata']['sheets'] = ['Sheet1']
            else:
                # Read Excel file (all sheets)
                excel_file = pd.ExcelFile(filepath)
                result['metadata']['sheets'] = excel_file.sheet_names
                
                # Read first sheet or all sheets
                if len(excel_file.sheet_names) == 1:
                    df = pd.read_excel(filepath)
                else:
                    # Process all sheets
                    all_dfs = {}
                    for sheet_name in excel_file.sheet_names:
                        all_dfs[sheet_name] = pd.read_excel(filepath, sheet_name=sheet_name)
                    
                    # Combine for processing
                    df = pd.concat(all_dfs.values(), ignore_index=True)
                    result['dataframes'] = [{'name': k, 'data': v} for k, v in all_dfs.items()]
            
            print(f"  Rows: {len(df)}")
            print(f"  Columns: {len(df.columns)}")
            
            # Extract metadata
            result['metadata'].update({
                'rows': len(df),
                'columns': len(df.columns),
                'column_names': df.columns.tolist(),
                'dtypes': df.dtypes.astype(str).to_dict()
            })
            
            # Convert to text representation
            text_parts = []
            
            # Add column names
            text_parts.append("Columns: " + ", ".join(df.columns))
            text_parts.append("")
            
            # Add summary statistics for numeric columns
            numeric_cols = df.select_dtypes(include=['number']).columns
            if len(numeric_cols) > 0:
                text_parts.append("SUMMARY STATISTICS:")
                summary = df[numeric_cols].describe()
                text_parts.append(summary.to_string())
                text_parts.append("")
            
            # Add data rows (limit to first 1000 for memory)
            text_parts.append("DATA:")
            text_parts.append(df.head(1000).to_string())
            
            result['text'] = '\n'.join(text_parts)
            
            # Create chunks from rows
            result['chunks'] = self._chunk_dataframe(df)
            
            # Store table representation
            result['tables'].append({
                'name': 'Main Data',
                'data': df.head(100).values.tolist(),  # First 100 rows
                'columns': df.columns.tolist()
            })
            
            # Processing complete
            processing_time = time.time() - start_time
            result['processing_time'] = processing_time
            
            print(f"\n{'='*70}")
            print(f" EXCEL PROCESSING COMPLETE")
            print(f"{'='*70}")
            print(f"  Rows: {len(df)}")
            print(f"  Columns: {len(df.columns)}")
            print(f"  Chunks: {len(result['chunks'])}")
            print(f"  Time: {processing_time:.1f}s")
            print(f"{'='*70}\n")
            
            return result
            
        except Exception as e:
            print(f"\n Excel Processing Error: {e}")
            import traceback
            traceback.print_exc()
            
            result['processing_time'] = time.time() - start_time
            result['error'] = str(e)
            return result
    
    def _chunk_dataframe(self, df: pd.DataFrame, chunk_size: int = 50) -> List[Dict]:
        """Create chunks from dataframe rows"""
        chunks = []
        
        for i in range(0, len(df), chunk_size):
            chunk_df = df.iloc[i:i+chunk_size]
            
            # Convert chunk to text
            chunk_text = chunk_df.to_string()
            
            # Add summary if numeric data exists
            numeric_cols = chunk_df.select_dtypes(include=['number']).columns
            if len(numeric_cols) > 0:
                summary = chunk_df[numeric_cols].describe().to_string()
                chunk_text += f"\n\nSummary:\n{summary}"
            
            chunks.append({
                'chunk_index': len(chunks),
                'text': chunk_text,
                'section': f'Rows {i+1}-{min(i+chunk_size, len(df))}',
                'char_count': len(chunk_text),
                'row_start': i,
                'row_end': min(i+chunk_size, len(df))
            })
        
        return chunks
    
    def analyze_numeric_columns(self, filepath: str) -> Dict:
        """Analyze numeric columns for graphs"""
        try:
            df = pd.read_excel(filepath) if filepath.endswith('.xlsx') else pd.read_csv(filepath)
            
            numeric_cols = df.select_dtypes(include=['number']).columns
            
            analysis = {
                'columns': numeric_cols.tolist(),
                'statistics': {},
                'correlations': {}
            }
            
            for col in numeric_cols:
                analysis['statistics'][col] = {
                    'mean': float(df[col].mean()),
                    'median': float(df[col].median()),
                    'std': float(df[col].std()),
                    'min': float(df[col].min()),
                    'max': float(df[col].max())
                }
            
            # Correlations
            if len(numeric_cols) > 1:
                corr_matrix = df[numeric_cols].corr()
                analysis['correlations'] = corr_matrix.to_dict()
            
            return analysis
            
        except Exception as e:
            print(f"Analysis error: {e}")
            return {}
