# linear_algebra 문제 검수본

Template: `linear_algebra.la_01_matrix_algebra.la.matrix.system_form.matrix_to_vector_equation.v1`

## 1. 시작 seed 17 (실제 seed 17)

[전체 JSON](start_17_actual_17.json)

**문제**

주어진 A와 b에 대하여 A x = b를 A의 열벡터들의 선형결합 형태인 벡터 방정식으로 나타내시오.
A = Matrix([[-2/3, -1], [3, -3]]), b = Matrix([[-2], [1/3]])

**정답**

```json
"Eq(Matrix([\n[-2*x_1/3 - x_2],\n[ 3*x_1 - 3*x_2]]), Matrix([\n[ -2],\n[1/3]]))"
```

## 2. 시작 seed 18 (실제 seed 19)

[전체 JSON](start_18_actual_19.json)

**문제**

주어진 A와 b에 대하여 A x = b를 A의 열벡터들의 선형결합 형태인 벡터 방정식으로 나타내시오.
A = Matrix([[3, 1], [0, 1]]), b = Matrix([[1], [1]])

**정답**

```json
"Eq(Matrix([\n[3*x_1 + x_2],\n[        x_2]]), Matrix([\n[1],\n[1]]))"
```

## 3. 시작 seed 20 (실제 seed 20)

[전체 JSON](start_20_actual_20.json)

**문제**

주어진 A와 b에 대하여 A x = b를 A의 열벡터들의 선형결합 형태인 벡터 방정식으로 나타내시오.
A = Matrix([[-1, 3], [1, -3]]), b = Matrix([[1/3], [-3]])

**정답**

```json
"Eq(Matrix([\n[-x_1 + 3*x_2],\n[ x_1 - 3*x_2]]), Matrix([\n[1/3],\n[ -3]]))"
```
