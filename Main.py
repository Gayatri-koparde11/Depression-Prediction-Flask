#======================= IMPORT PACKAGES =============================

import pandas as pd
from sklearn.model_selection import train_test_split
import warnings
warnings.filterwarnings('ignore')
from sklearn import preprocessing
from sklearn import metrics
import matplotlib.pyplot as plt
import seaborn as sns

#===================== 1. DATA SELECTION ==============================

#=== READ A DATASET ====

data_frame=pd.read_csv("Data.csv")


print("------------------------------------")
print(" 1.Data Selection ")
print("------------------------------------")
print()
print(data_frame.head(20))


#=====================  2.DATA PREPROCESSING ==========================


#=== CHECK MISSING VALUES ===

print("-------------------------------------------------------")
print("                    2.Preprocessing                  ")
print("-------------------------------------------------------")
print()
print("-------------------------------------------------------------")
print("Before Checking missing values ")
print("-------------------------------------------------------------")
print()
print(data_frame.isnull().sum())



#=== LABEL ENCODING ===

label_encoder = preprocessing.LabelEncoder() 

print("-------------------------------------------------------------")
print(" Before label encoding ")
print("------------------------------------------- ------------------")
print()
print(data_frame['label'].head(15))



data_frame['label']= label_encoder.fit_transform(data_frame['label'])

print("-------------------------------------------------------------")
print(" After label encoding ")
print("-------------------------------------------------------------")
print()
print(data_frame['label'].head(15))



#=============================== 3. DATA SPLITTING ============================

X=data_frame.drop('label',axis=1)
y=data_frame['label']


X_train, X_test,y_train, y_test = train_test_split(X, y, test_size=0.4, random_state=1)

print("-------------------------------------------------------------")
print(" Data Splitting ")
print("-------------------------------------------------------------")
print()
print("Total No.of data's in dataset: ", data_frame.shape[0])
print()
print("Total No.of training data's  : ", X_train.shape[0])
print()
print("Total No.of testing data's  : ", X_test.shape[0])



#=============================== 4. CLASSIFICATION ============================


#==========================================
#  RANDOM FOREST 
#==========================================

from sklearn.ensemble import RandomForestClassifier


rf=RandomForestClassifier()


rf.fit(X_train, y_train)
 
y_pred_rf = rf.predict(X_test)

acc_rf=metrics.accuracy_score(y_pred_rf,y_test)*100


cm_rf=metrics.confusion_matrix(y_pred_rf,y_test)


print("----------------------------------------")
print("Randomforest Classifier")
print("------------------------------------")
print()
print("1. Accuracy =",acc_rf,'%' )
print()
print(metrics.classification_report(y_pred_rf,y_test))

# === CONFUSION MATRIX ===

sns.heatmap(cm_rf, annot=True)
plt.title("Confusion matrix for Random forest")
plt.show()



#==========================================
#  LOGISTIC REGRESSION
#==========================================

from sklearn.tree import DecisionTreeClassifier

dt=DecisionTreeClassifier()

dt.fit(X_train, y_train)
 
y_pred_dt = dt.predict(X_test)

acc_dt = metrics.accuracy_score(y_pred_dt,y_test)*100


cm_dt = metrics.confusion_matrix(y_pred_dt,y_test)


print("----------------------------------------")
print("Decision Tree Classifier")
print("------------------------------------")
print()
print("1. Accuracy =",acc_dt,'%' )
print()
print(metrics.classification_report(y_pred_dt,y_test))

# === CONFUSION MATRIX ===

sns.heatmap(cm_dt, annot=True)
plt.title("Confusion matrix for Decision Tree")
plt.show()




# ------------------ COMPARISON GRAPH 


import seaborn as sns
sns.barplot(x=['Random Forest','Decision Tree'],y=[acc_rf,acc_dt])
plt.title("Comparion Graph")
plt.show()



import pickle
with open('model.pickle', 'wb') as f:
    pickle.dump(rf, f)




import pickle
with open('finpred.pickle', 'wb') as f:
    pickle.dump(y_pred_rf, f)