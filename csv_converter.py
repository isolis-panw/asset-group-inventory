import argparse
import pandas as pd
import os
import sys

def main():
    parser = argparse.ArgumentParser(description="Convert between CSV and Excel formats.")
    parser.add_argument("input_file", help="The input file to convert (.csv, .xlsx, .xls)")
    parser.add_argument("-o", "--output_file", help="The output file name (optional). If not provided, it will use the input file's name with the new extension.")

    args = parser.parse_args()
    input_file = args.input_file
    output_file = args.output_file

    if not os.path.exists(input_file):
        print(f"Error: Input file '{input_file}' not found.")
        sys.exit(1)

    file_ext = os.path.splitext(input_file)[1].lower()

    try:
        if file_ext == '.csv':
            if not output_file:
                output_file = os.path.splitext(input_file)[0] + '.xlsx'

            print(f"Converting CSV to Excel: {input_file} -> {output_file}")
            df = pd.read_csv(input_file)
            df.to_excel(output_file, index=False)
            print("Conversion successful!")

        elif file_ext in ['.xlsx', '.xls']:
            if not output_file:
                output_file = os.path.splitext(input_file)[0] + '.csv'

            print(f"Converting Excel to CSV: {input_file} -> {output_file}")
            df = pd.read_excel(input_file)
            df.to_csv(output_file, index=False)
            print("Conversion successful!")

        else:
            print(f"Error: Unsupported file extension '{file_ext}'. Please provide a .csv or .xlsx/.xls file.")
            sys.exit(1)

    except Exception as e:
        print(f"An error occurred during conversion: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
