import argparse 
import pandas as pd
from analyze_subsidies import find_files_for_sub_id

#===============================================================
# Run example:

# python -m eval.evaluate --sub_id 118

#===============================================================


# predict, call LLM via analyze()







# score, do not call LLM via analyze()









if __name__ == "__main__":
	parser = argparse.ArgumentParser(description="Evaluate LLM analysis of subsidies against ground truths")
	parser.add_argument("--sub_id", type =int, help="Subsidy ID (e.g., 2041).", default=None)
	parser.add_argument("--golden_set", help="File that hold the golden set, i.e. ground truth", default="eval/golden_set_corrected.csv")
	parser.add_argument("--texts_dir", help="folder with text documents to be read by the LLM", default="texts/")
	args = parser.parse_args()

	sub_id = args.sub_id
	golden_set = args.golden_set

	print(f"\nsubID = {sub_id}")
	print(f"golden_set = {golden_set}\n")

	# Load golden set into pandas dataframe
	df_golden_set = pd.read_csv(golden_set)

	print(f"\nThe golden set contains these subIDs: {df_golden_set["subv_id"].tolist()}\n")

	if sub_id is not None:
		
		print(f"Evaluating a single subID: {sub_id}")

		if sub_id in df_golden_set["subv_id"].tolist():
		
			df_golden_set = df_golden_set[df_golden_set["subv_id"] == sub_id].copy()
			# df_golden_set["files"] = df_golden_set["subv_id"].astype(str).apply(lambda sub_id: find_files_for_sub_id(sub_id, args.texts_dir))
		else :
			print(f">>> subID {sub_id} is not in golden set!! Exits\n")
			exit(1)
	else:
		print("Evaluating the full golden set")

	
	df_golden_set["files"] = df_golden_set["subv_id"].astype(str).apply(lambda sub_id: find_files_for_sub_id(sub_id, args.texts_dir))
	df_golden_set["status"] = df_golden_set["files"].apply(lambda files: "ready" if files else "no_input")

	print("\nDATA FRAME WITH FILES and STATUS\n", df_golden_set[["subv_id","files","status"]])


